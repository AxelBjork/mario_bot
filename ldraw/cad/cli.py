"""Unified engineering CLI for LEGO 72037 RC Kart CAD checks, audits, reports, 3D exports, and tests."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

from ldraw.cad.audit import run_mechanical_audit
from ldraw.cad.connectivity import run_connectivity_audit
from ldraw.cad.generate import OUT_DIR, generate_all
from ldraw.cad.glb import export_3d_bundle
from ldraw.cad.kart_instructions import PDF_NAME, STEP_INDEX, build_assembly_pdf
from ldraw.cad.model import Kart
from ldraw.cad.package import archive_review
from ldraw.cad.paths import LIBRARY, ROOT, SHADOW, source_tree_sha256
from ldraw.cad.penetration import run_penetration_audit
from ldraw.cad.regression_register import write_unresolved_contact_register
from ldraw.cad.steering import SteeringFixture
from ldraw.cad.stock import build_stock_reference
from ldraw.cad.stock_audit import run_stock_reference_audit
from ldraw.cad.validation import validate_kart

COMMITTED_DIR = ROOT / "models/kart"


def _source_tree_sha256() -> str:
    return source_tree_sha256()[0]


def _sync_to_committed(src_dir: Path, dst_dir: Path = COMMITTED_DIR):
    """Sync tracked CAD, JSON, CSV, XML, renders, and review artifacts into models/kart/ (skipping GLBs and raw traces)."""
    skip_dirs = {"3d-models", "traces"}
    skip_suffixes = {".glb", ".zip"}
    copied = 0
    synced_rels = set()
    for p in sorted(src_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(src_dir)
        if any(part in skip_dirs for part in rel.parts) or p.suffix.lower() in skip_suffixes:
            continue
        target = dst_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
        synced_rels.add(rel)
        copied += 1
    # Prune stale committed files that no longer exist in the fresh build (e.g. legacy M2 U-joint close-up)
    pruned = 0
    if dst_dir.is_dir():
        for old in sorted(dst_dir.rglob("*")):
            if not old.is_file():
                continue
            rel = old.relative_to(dst_dir)
            if rel not in synced_rels:
                old.unlink()
                pruned += 1
    print(f"Synced {copied} tracked review/CAD files from {src_dir} -> {dst_dir} (pruned {pruned} stale files)")


def cmd_setup(_args) -> int:
    rc = subprocess.call(["bash", str(ROOT / "scripts/setup-ldraw.sh")], cwd=ROOT)
    if rc != 0:
        return rc
    print("\nEnvironment check:")
    for mod in ("numpy", "PIL", "moderngl", "fcl", "rtree"):
        try:
            __import__(mod)
            print(f"  [OK]   python module '{mod}'")
        except ImportError:
            print(f"  [MISS] python module '{mod}' — install via: pip install -r ldraw/requirements.txt")
            rc = 1
    cargo = shutil.which("cargo")
    print(f"  [{'OK' if cargo else 'MISS'}]   cargo ({cargo or 'not found in PATH'})")
    print(f"  [{'OK' if LIBRARY.is_dir() else 'MISS'}]   LDraw library ({LIBRARY})")
    print(f"  [{'OK' if SHADOW.is_dir() else 'MISS'}]   LDCad shadow library ({SHADOW})")
    return rc


def cmd_status(args) -> int:
    live_sha = _source_tree_sha256()
    targets = [args.dir.resolve()] if args.dir else [COMMITTED_DIR, OUT_DIR]
    shown = False
    for d in targets:
        manifest_p = d / "artifact-manifest.json"
        val_p = d / "validation.json"
        if not manifest_p.is_file() and not val_p.is_file():
            continue
        shown = True
        print(f"=== {d.relative_to(ROOT) if d.is_relative_to(ROOT) else d} ===")
        if manifest_p.is_file():
            m = json.loads(manifest_p.read_text(encoding="utf-8"))
            saved_sha = m.get("cad_source_sha256", "")
            fresh = "FRESH (matches ldraw/cad)" if saved_sha == live_sha else "STALE (ldraw/cad has newer edits)"
            git_m = m.get("git", {})
            print(f"  Revision  : {git_m.get('branch', '?')}@{git_m.get('base_commit_short', '?')} | {fresh}")
            s = m.get("exported_model_summary", {})
            print(f"  Model     : {s.get('total_cad_placements', '?')} pcs | mass={s.get('estimated_mass_kg', '?')} kg | build_ready={s.get('build_ready')}")
        if val_p.is_file():
            v = json.loads(val_p.read_text(encoding="utf-8"))
            print(f"  Scoped CAD: passed={v.get('scoped_cad_checks_passed')} | clearance={v['ground_clearance']['minimum_mm']} mm (body {v['ground_clearance']['body_and_chassis_minimum_mm']} mm)")
        mech_p = d / "mechanical-audit.json"
        if mech_p.is_file():
            mech = json.loads(mech_p.read_text(encoding="utf-8"))
            sb, ge = mech["shaft_bearings"], mech["gear_engagement"]
            print(f"  Mechanical: passed={mech['mechanical_audit_passed']} | bearings={sb['passed_checks']}/{sb['total_checks']} | gears={ge['passed_checks']}/{ge['total_checks']}")
        pen_p = d / "penetration-audit.json"
        if pen_p.is_file():
            pen = json.loads(pen_p.read_text(encoding="utf-8"))
            t = pen.get("interference_tiers", {})
            cont = pen.get("narrow_phase_containment_pairs", 0)
            clean_all = pen.get("clean_of_all_interferences", t.get("total", 1) == 0) and cont == 0
            print(f"  BVH N x N : clean(all)={clean_all} | severe={t.get('severe_gt_1_5mm', '?')} moderate={t.get('moderate_0_4_to_1_5mm', '?')} grazing={t.get('grazing_le_0_4mm', '?')} contain={cont}")
        conn_p = d / "connectivity-audit.json"
        if conn_p.is_file():
            conn = json.loads(conn_p.read_text(encoding="utf-8"))
            pg = conn["physical_contact_graph"]
            print(f"  Connect   : fully_connected={pg['fully_physically_connected']} | components={pg['component_count']} | floating={pg['floating_brick_count']} | single_conn_custom={conn['single_connection_custom_parts_count']}")
        print()
    if not shown:
        print("No exported artifacts found yet. Run: scripts/kart check  or  scripts/kart report")
    return 0


def cmd_check(args) -> int:
    out_dir = args.output.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    kart = Kart()

    print(f"Running engineering checks -> {out_dir}")
    print("[1/4] Scoped CAD validation (33-pose sweep, gear sweeps, wiring, reconciliation, lifts)...")
    val, _, _ = validate_kart(kart, out_dir)
    (out_dir / "wiring.json").write_text(json.dumps(val["wiring_and_service_access"], indent=2) + "\n", encoding="utf-8")

    print("[2/4] Deep mechanical audit (bore-axis orientation + positive gear/rack tooth engagement)...")
    mech = run_mechanical_audit(kart, out_dir)

    print("[3/4] LDCad snap-connectivity & floating-brick audit...")
    conn = run_connectivity_audit(kart, out_dir)

    pen = None
    st_aud = None
    if not args.fast:
        print("[4/4] Full N x N BVH penetration + containment + stock-reference audit...")
        pen = run_penetration_audit(kart, out_dir)
        st_aud = run_stock_reference_audit(pen, out_dir, kart=kart)
        write_unresolved_contact_register(out_dir, pen, conn, mech, st_aud)
    else:
        print("[4/4] Skipping full N x N BVH penetration audit (--fast).")

    sb = mech["shaft_bearings"]
    ge = mech["gear_engagement"]
    pg = conn["physical_contact_graph"]
    sg = conn["verified_snap_graph"]
    cc = conn.get("connectivity_classification", {})
    cat_d_ok = cc.get("category_d_resolved", True)
    cat_c_ifaces = cc.get("category_c_body_to_chassis_interfaces", {})
    cat_c_ok = (not cat_c_ifaces) or all(v.get("verified") for v in cat_c_ifaces.values())

    print("\n================ KART ENGINEERING SCORECARD ================")
    print(f"  [{'PASS' if val['scoped_cad_checks_passed'] else 'FAIL'}] Scoped CAD checks       : wheels/wiring/donor/lifts/clearance")
    print(f"  [{'PASS' if sb['all_bearings_valid'] else 'OPEN'}] Bearing bore axes       : {sb['passed_checks']}/{sb['total_checks']} passed")
    for f in sb["failures"]:
        print(f"         -> {f['shaft']} <-> {f['support']} ({f['reason']})")
    print(f"  [{'PASS' if ge['all_gears_engaged'] else 'OPEN'}] Positive gear mesh      : {ge['passed_checks']}/{ge['total_checks']} passed")
    for f in ge["failures"]:
        print(f"         -> {f['pair']} ({f['reason']}, overlap={f['radial_tooth_overlap_mm']:+.3f} mm)")
    print(f"  [{'PASS' if pg['fully_physically_connected'] and cat_d_ok and cat_c_ok else 'OPEN'}] Connectivity (A/B/C/D)  : phys={pg['component_count']} (floating={pg['floating_brick_count']}), snap_main={sg['main_component_size']}/{conn['placements_checked']}, Cat D={cc.get('category_d_new_part_defects_count', 0)}, Cat C={cc.get('category_c_interfaces_verified', '0/0')}")
    pen_clean = True
    if pen is not None:
        t = pen["interference_tiers"]
        cont = pen.get("narrow_phase_containment_pairs", 0)
        inv_dbix = st_aud.get("non_mario_defects_invalidating_new_mounting_or_removal_count", 0)
        pen_clean = (
            pen["clean_of_all_interferences"]
            and cont == 0
            and st_aud["unresolved_stock_interferences_count"] == 0
            and inv_dbix == 0
        )
        print(f"  [{'PASS' if pen_clean else 'OPEN'}] N x N BVH penetration   : severe(>1.5mm)={t['severe_gt_1_5mm']}, moderate(0.4..1.5mm)={t['moderate_0_4_to_1_5mm']}, grazing(<=0.4mm)={t['grazing_le_0_4mm']}, contain={cont}")
        print(f"  [{'PASS' if st_aud['unresolved_stock_interferences_count'] == 0 and inv_dbix == 0 else 'OPEN'}] Stock-reference audit   : {st_aud['total_stock_relative_contacts_audited']} audited, {st_aud['unresolved_stock_interferences_count']} unresolved, {inv_dbix}/{st_aud.get('non_mario_source_reconstruction_defects_count', 0)} non-Mario DBIX invalidating")
    print(f"  [INFO] Build ready             : {val['build_ready']} (physical bench test required)")
    print(f"  Reports                        : {out_dir}")
    print("============================================================")

    all_clean = (
        val["scoped_cad_checks_passed"]
        and mech["mechanical_audit_passed"]
        and pg["fully_physically_connected"]
        and cat_d_ok
        and cat_c_ok
        and pen_clean
    )
    return 1 if (args.strict and not all_clean) else 0


def cmd_report(args) -> int:
    out_dir = args.output.resolve()
    generate_all(
        out_dir,
        export_3d=args.models_3d,
        deep_audits=not args.skip_deep_audits,
        render=not args.no_render,
    )
    if args.sync_committed:
        _sync_to_committed(out_dir, COMMITTED_DIR)
    if args.archive:
        archive_review(out_dir, args.archive.resolve(), Kart().lib, title="LEGO 72037 RC V5 M3.1 Prototype Release Review")
        print(f"Portable review archive written: {args.archive.resolve()}")
    return 0


def cmd_3d(args) -> int:
    out_dir = args.output.resolve()
    lib, _, _, _, _, _, stock_secs = build_stock_reference()
    kart = Kart(lib)
    fix = SteeringFixture(lib)
    res = export_3d_bundle(out_dir, lib, kart, stock_secs, fix)
    print(f"Exported 3D models -> {out_dir}")
    for name, info in res.items():
        mb = info["bytes"] / (1024 * 1024)
        extra = f" ({info['unique_meshes']} instanced meshes)" if "unique_meshes" in info else ""
        print(f"  {name:24s} {mb:6.2f} MB{extra}")
    return 0


def cmd_test(args) -> int:
    rc = 0
    if not args.rust_only:
        print("=== Python CAD tests (ldraw/cad) ===")
        rc_py = subprocess.call([sys.executable, "-m", "unittest", "discover", "-s", "ldraw/cad", "-v"], cwd=ROOT)
        rc = rc or rc_py
    if not args.python_only:
        print("\n=== Rust simulator tests (kart-sim) ===")
        cargo = shutil.which("cargo")
        if not cargo:
            print("ERROR: cargo not found in PATH", file=sys.stderr)
            return 1
        rc_rs = subprocess.call([cargo, "test", "--locked", "-p", "kart-sim"], cwd=ROOT)
        rc = rc or rc_rs
    return rc


def cmd_instructions(args) -> int:
    out_dir = args.output.resolve()
    kart = Kart()
    res = build_assembly_pdf(kart, out_dir)
    print(f"Wrote {res['pdf_path']} ({res['pages']} pages, {res['steps']} steps)")
    if args.sync_committed:
        COMMITTED_DIR.mkdir(parents=True, exist_ok=True)
        for fname in (PDF_NAME, STEP_INDEX):
            shutil.copy2(out_dir / fname, COMMITTED_DIR / fname)
        print(f"Synced {PDF_NAME} and {STEP_INDEX} -> {COMMITTED_DIR}")
    return 0


def cmd_prototype(args) -> int:
    return subprocess.call([sys.executable, "-m", "ldraw.cad.generate_prototype", *args.extra], cwd=ROOT)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scripts/kart",
        description="Unified engineering helper for LEGO 72037 RC Kart checks, audits, reports, 3D exports, and tests.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_setup = sub.add_parser("setup", help="Install LDraw + LDCad shadow libraries and check Python/Rust toolchain")
    p_setup.set_defaults(func=cmd_setup)

    p_status = sub.add_parser("status", help="Show fast dashboard of committed/build CAD status & manifest freshness")
    p_status.add_argument("--dir", type=Path, help="Specific output directory to inspect")
    p_status.set_defaults(func=cmd_status)

    p_check = sub.add_parser("check", help="Run scoped validation + bore-axis + gear-mesh + connectivity + BVH penetration audits")
    p_check.add_argument("--output", type=Path, default=OUT_DIR, help="Output directory for audit JSON/MD files")
    p_check.add_argument("--fast", action="store_true", help="Skip full N x N BVH penetration audit (~10s total)")
    p_check.add_argument("--strict", action="store_true", help="Exit with code 1 if any scoped or deep audit is still open")
    p_check.set_defaults(func=cmd_check)

    p_report = sub.add_parser("report", help="Generate full synchronized CAD, audits, dynamics, renders, review.md & manifest")
    p_report.add_argument("--output", type=Path, default=OUT_DIR, help="Output directory (default: build/kart)")
    p_report.add_argument("--models-3d", action="store_true", help="Also export instanced GLB + side-by-side MPD models")
    p_report.add_argument("--no-render", action="store_true", help="Skip orthographic PNG renders")
    p_report.add_argument("--skip-deep-audits", action="store_true", help="Skip bore/penetration/connectivity deep audits")
    p_report.add_argument("--archive", type=Path, help="Also bundle a self-contained portable review ZIP")
    p_report.add_argument("--sync-committed", action="store_true", help="Copy tracked CAD/JSON/renders/review into models/kart/")
    p_report.set_defaults(func=cmd_report)

    p_3d = sub.add_parser("3d", help="Export compact instanced .glb 3D models and side-by-side .mpd")
    p_3d.add_argument("--output", type=Path, default=OUT_DIR / "3d-models", help="Destination folder for 3D files")
    p_3d.set_defaults(func=cmd_3d)

    p_inst = sub.add_parser("instructions", help="Generate printable A4 step-by-step assembly instructions PDF")
    p_inst.add_argument("--output", type=Path, default=OUT_DIR, help="Output directory (default: build/kart)")
    p_inst.add_argument("--sync-committed", action="store_true", help="Copy PDF and construction-steps.json into models/kart/")
    p_inst.set_defaults(func=cmd_instructions)

    p_test = sub.add_parser("test", help="Run Python CAD unit tests and Rust kart-sim tests")
    g = p_test.add_mutually_exclusive_group()
    g.add_argument("--python-only", action="store_true", help="Run only Python CAD tests")
    g.add_argument("--rust-only", action="store_true", help="Run only Rust kart-sim tests")
    p_test.set_defaults(func=cmd_test)

    p_proto = sub.add_parser("prototype", help="Run bench prototype generator (forwards remaining args)")
    p_proto.add_argument("extra", nargs=argparse.REMAINDER)
    p_proto.set_defaults(func=cmd_prototype)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
