//! Write-only originals and a separate, size-limited archive of live clips.
use axum::{
    body::Body,
    http::{header, HeaderMap, StatusCode},
    Json,
};
use http_body_util::BodyExt;
use ring::digest::{Context, SHA256};
use serde::Serialize;
use std::{
    fs,
    io::{self, Read},
    path::{Path, PathBuf},
    time::Duration,
};
use tokio::{io::AsyncWriteExt, sync::Semaphore, time::timeout};

const MAX_BYTES: u64 = 4 * 1024 * 1024 * 1024;
static UPLOAD: Semaphore = Semaphore::const_new(1);
type Failure = (StatusCode, &'static str);

#[derive(Serialize)]
pub struct Receipt {
    name: String,
    bytes: u64,
    duplicate: bool,
}

fn storage_error(error: io::Error) -> Failure {
    eprintln!("Saving recording: {error}");
    (
        StatusCode::INTERNAL_SERVER_ERROR,
        "Server could not store and verify the video.",
    )
}

// Never use a client-supplied filename. These signatures identify containers,
// not codecs or whether a particular browser can decode the video.
fn extension(prefix: &[u8]) -> Result<&'static str, Failure> {
    match prefix {
        [_, _, _, _, b'f', b't', b'y', b'p', b'q', b't', b' ', b' '] => Ok("mov"),
        [_, _, _, _, b'f', b't', b'y', b'p', ..] => Ok("mp4"),
        [0x1a, 0x45, 0xdf, 0xa3, ..] => Ok("webm"),
        [b'R', b'I', b'F', b'F', _, _, _, _, b'A', b'V', b'I', b' '] => Ok("avi"),
        _ => Err((
            StatusCode::UNSUPPORTED_MEDIA_TYPE,
            "Choose an MP4, MOV, WebM or AVI file.",
        )),
    }
}

// Only ever unlink the temporary name we successfully created, including on
// disconnect. Publishing uses a separate hard link that cannot replace a file.
struct Staging(PathBuf);

impl Drop for Staging {
    fn drop(&mut self) {
        if let Err(error) = fs::remove_file(&self.0) {
            eprintln!("Removing partial recording: {error}");
        }
    }
}

fn stage(root: &Path) -> io::Result<(Staging, fs::File)> {
    let mut directory = fs::DirBuilder::new();
    let mut options = fs::OpenOptions::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt};
        directory.mode(0o700);
        options.mode(0o600);
    }
    directory.recursive(true).create(root)?;
    let path = root.join(format!(".{}.part", crate::run_log::new_id()));
    let file = options.create_new(true).write(true).open(&path)?;
    Ok((Staging(path), file))
}

fn verify(path: &Path, expected: &[u8]) -> io::Result<()> {
    let mut file = fs::File::open(path)?;
    let mut digest = Context::new(&SHA256);
    let mut buffer = vec![0; 128 * 1024];
    loop {
        let n = file.read(&mut buffer)?;
        if n == 0 {
            break;
        }
        digest.update(&buffer[..n]);
    }
    if digest.finish().as_ref() != expected {
        return Err(io::Error::other("recording checksum mismatch"));
    }
    Ok(())
}

const LIVE_LIMIT: u64 = 1024 * 1024 * 1024;
const STAMP: &str = "%Y-%m-%d_%H-%M-%S%.6f";

fn recordings_dir() -> PathBuf {
    std::env::var_os("MARIO_RECORDINGS_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("recordings/videos"))
}

fn live_dir() -> io::Result<PathBuf> {
    let dir = recordings_dir().join("live");
    match dir.symlink_metadata() {
        Ok(meta) if meta.is_dir() => Ok(dir),
        Ok(_) => Err(io::Error::other("expected a private live directory")),
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(dir),
        Err(e) => Err(e),
    }
}

#[derive(Serialize)]
pub struct Usage {
    used: u64,
    limit: u64,
}

struct Archive {
    clips: Vec<(String, u64)>,
    used: u64,
}

impl Archive {
    // Only recognize flat, regular files in our own UTC timestamp + hash format.
    fn scan(dir: &Path) -> io::Result<Self> {
        let mut clips = Vec::new();
        let mut used = 0;
        for entry in fs::read_dir(dir)? {
            let entry = entry?;
            let Ok(name) = entry.file_name().into_string() else {
                continue;
            };
            let Some((date, suffix)) = name.rsplit_once('_') else {
                continue;
            };
            let Some((hash, ext)) = suffix.split_once('.') else {
                continue;
            };
            if !matches!(ext, "mp4" | "webm")
                || hash.len() != 64
                || !hash.bytes().all(|b| b.is_ascii_hexdigit())
                || date.len() != 26
                || chrono::NaiveDateTime::parse_from_str(date, STAMP).is_err()
                || !entry.file_type()?.is_file()
            {
                continue;
            }
            let size = entry.metadata()?.len();
            used += size;
            clips.push((name, size));
        }
        clips.sort_unstable();
        Ok(Self { clips, used })
    }

    fn publish(
        self,
        dir: &Path,
        staged: &Path,
        suffix: &str,
        hash: &[u8],
        limit: u64,
    ) -> io::Result<(String, bool)> {
        let suffix = format!("_{suffix}");
        if let Some((name, _)) = self.clips.iter().find(|(name, _)| name.ends_with(&suffix)) {
            verify(&dir.join(name), hash)?;
            return Ok((name.clone(), true));
        }
        let bytes = staged.metadata()?.len();
        if bytes > limit {
            return Err(io::Error::other("clip exceeds storage limit"));
        }
        let now: chrono::DateTime<chrono::Utc> = std::time::SystemTime::now().into();
        let name = format!("{}{suffix}", now.format(STAMP));
        fs::hard_link(staged, dir.join(&name))?;
        // Never evict on a failed transfer. Publish and sync the verified copy first.
        #[cfg(unix)]
        fs::File::open(dir)?.sync_all()?;
        let mut total = self.used + bytes;
        for (old, size) in self.clips {
            if total <= limit {
                break;
            }
            fs::remove_file(dir.join(old))?;
            total -= size;
        }
        Ok((name, false))
    }
}

pub async fn usage() -> Result<Json<Usage>, Failure> {
    tokio::task::spawn_blocking(|| {
        let dir = live_dir()?;
        let used = if dir.try_exists()? {
            Archive::scan(&dir)?.used
        } else {
            0
        };
        Ok(Json(Usage {
            used,
            limit: LIVE_LIMIT,
        }))
    })
    .await
    .map_err(|e| storage_error(io::Error::other(e)))?
    .map_err(storage_error)
}

pub async fn upload(
    headers: HeaderMap,
    mut body: Body,
) -> Result<(StatusCode, Json<Receipt>), Failure> {
    // Require a non-simple request. The simulator grants no cross-origin access.
    if !headers.get("x-save-recording").is_some_and(|v| v == "1") {
        return Err((StatusCode::FORBIDDEN, "Missing save request."));
    }
    let bytes = headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok()?.parse::<u64>().ok())
        .ok_or((StatusCode::LENGTH_REQUIRED, "Missing file length."))?;
    let live = match headers.get("x-recording-source") {
        None => false,
        Some(value) if value == "live" => true,
        _ => return Err((StatusCode::BAD_REQUEST, "Unknown recording source.")),
    };
    if live && bytes > 52 * 1024 * 1024 {
        return Err((StatusCode::PAYLOAD_TOO_LARGE, "Live clip exceeds 52 MiB."));
    }
    if bytes > MAX_BYTES {
        return Err((StatusCode::PAYLOAD_TOO_LARGE, "Video exceeds 4 GiB."));
    }
    let permit = UPLOAD.try_acquire().map_err(|_| {
        (
            StatusCode::TOO_MANY_REQUESTS,
            "Another video is being saved.",
        )
    })?;
    let root = if live {
        live_dir().map_err(storage_error)?
    } else {
        recordings_dir()
    };
    let (staging, file) = stage(&root).map_err(storage_error)?;
    let mut file = tokio::fs::File::from_std(file);
    let mut digest = Context::new(&SHA256);
    let mut prefix = Vec::with_capacity(12);
    let mut received = 0;
    while let Some(frame) = timeout(Duration::from_secs(60), body.frame())
        .await
        .map_err(|_| (StatusCode::REQUEST_TIMEOUT, "Upload timed out."))?
    {
        let frame = frame.map_err(|_| (StatusCode::BAD_REQUEST, "Upload interrupted."))?;
        let Ok(chunk) = frame.into_data() else {
            continue;
        };
        received += chunk.len() as u64;
        if received > bytes {
            return Err((StatusCode::BAD_REQUEST, "Unexpected video length."));
        }
        if prefix.len() < 12 {
            prefix.extend_from_slice(&chunk[..(12 - prefix.len()).min(chunk.len())]);
            if prefix.len() == 12 {
                extension(&prefix)?;
            }
        }
        digest.update(&chunk);
        file.write_all(&chunk).await.map_err(storage_error)?;
    }
    if received != bytes || received < 12 {
        return Err((StatusCode::BAD_REQUEST, "Incomplete video."));
    }
    let ext = extension(&prefix)?;
    if live && !matches!(ext, "mp4" | "webm") {
        return Err((
            StatusCode::UNSUPPORTED_MEDIA_TYPE,
            "Expected an MP4 or WebM clip.",
        ));
    }
    file.flush().await.map_err(storage_error)?;
    file.sync_all().await.map_err(storage_error)?;
    drop(file);
    let hash = digest.finish();
    tokio::task::spawn_blocking(move || {
        let _permit = permit;
        let hex: String = hash.as_ref().iter().map(|b| format!("{b:02x}")).collect();
        let name = format!("{hex}.{ext}");
        let destination = root.join(&name);
        verify(&staging.0, hash.as_ref())?;
        let (name, duplicate) = if live {
            let (clip, duplicate) = Archive::scan(&root)?.publish(
                &root,
                &staging.0,
                &name,
                hash.as_ref(),
                LIVE_LIMIT,
            )?;
            (format!("live/{clip}"), duplicate)
        } else {
            let duplicate = match fs::hard_link(&staging.0, &destination) {
                Ok(()) => false,
                Err(error) if error.kind() == io::ErrorKind::AlreadyExists => {
                    verify(&destination, hash.as_ref())?;
                    true
                }
                Err(error) => return Err(error),
            };
            (name, duplicate)
        };
        drop(staging);
        #[cfg(unix)]
        fs::File::open(root)?.sync_all()?;
        let status = if duplicate {
            StatusCode::OK
        } else {
            StatusCode::CREATED
        };
        Ok((
            status,
            Json(Receipt {
                name,
                bytes,
                duplicate,
            }),
        ))
    })
    .await
    .map_err(|e| storage_error(io::Error::other(e)))?
    .map_err(storage_error)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_old_live_clips_rotate_after_publication() {
        let root = std::env::temp_dir().join(crate::run_log::new_id());
        let dir = root.join("live");
        fs::create_dir(&root).unwrap();
        fs::create_dir(&dir).unwrap();
        fs::write(root.join("original.mp4"), b"original").unwrap();
        fs::write(dir.join("unmanaged.mp4"), b"other").unwrap();
        let publish = |n: u8| {
            let file = dir.join(".test.part");
            fs::write(&file, [n; 4]).unwrap();
            let hash = ring::digest::digest(&SHA256, &[n; 4]);
            let hex: String = hash.as_ref().iter().map(|b| format!("{b:02x}")).collect();
            let receipt = Archive::scan(&dir)
                .unwrap()
                .publish(&dir, &file, &format!("{hex}.mp4"), hash.as_ref(), 8)
                .unwrap();
            fs::remove_file(file).unwrap();
            receipt
        };
        let (first, _) = publish(1);
        std::thread::sleep(Duration::from_millis(2));
        let (second, _) = publish(2);
        assert_eq!(publish(1), (first.clone(), true));
        assert!(Archive::scan(&dir)
            .unwrap()
            .publish(&dir, &dir.join("missing"), "missing", &[], 8)
            .is_err());
        assert!(dir.join(&first).exists());
        let (third, _) = publish(3);
        assert!(!dir.join(first).exists());
        assert!(dir.join(second).exists() && dir.join(third).exists());
        assert_eq!(Archive::scan(&dir).unwrap().used, 8);
        assert_eq!(fs::read(root.join("original.mp4")).unwrap(), b"original");
        assert_eq!(fs::read(dir.join("unmanaged.mp4")).unwrap(), b"other");
        fs::remove_dir_all(root).unwrap();
    }
}
