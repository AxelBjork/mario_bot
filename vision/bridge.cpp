#include <algorithm>
#include <cmath>
#include <map>
#include <vector>
#include <opencv2/aruco.hpp>
#include <opencv2/calib3d.hpp>
#include <opencv2/imgproc.hpp>

extern "C" int detect_tags(const unsigned char* rgba, int width, int height,
                           double* output, int capacity) {
    try {
        cv::Mat grey;
        cv::cvtColor(cv::Mat(height, width, CV_8UC4, const_cast<unsigned char*>(rgba)),
                     grey, cv::COLOR_RGBA2GRAY);
        auto dictionary = cv::aruco::getPredefinedDictionary(cv::aruco::DICT_APRILTAG_36h11);
        auto parameters = cv::aruco::DetectorParameters::create();
        parameters->cornerRefinementMethod = cv::aruco::CORNER_REFINE_SUBPIX;
        std::vector<int> ids;
        std::vector<std::vector<cv::Point2f>> corners;
        cv::aruco::detectMarkers(grey, dictionary, corners, ids, parameters);
        int count = std::min(capacity, static_cast<int>(ids.size()));
        for (int i = 0; i < count; ++i) {
            *output++ = ids[i];
            for (auto corner : corners[i]) {
                *output++ = corner.x;
                *output++ = corner.y;
            }
        }
        return count;
    } catch (const cv::Exception&) {
        return -1;
    }
}

extern "C" int fit_pose(const double* camera, const double* objects, const double* pixels,
                        int count, double* output) {
    if (count < 4) return 0;
    try {
        cv::Matx33d k(camera[0], 0, camera[2], 0, camera[1], camera[3], 0, 0, 1);
        cv::Matx<double, 1, 5> distortion(camera[4], camera[5], camera[6], camera[7], camera[8]);
        std::vector<cv::Point3d> xyz;
        std::vector<cv::Point2d> uv;
        for (int i = 0; i < count; ++i) {
            xyz.emplace_back(objects[3*i], objects[3*i+1], objects[3*i+2]);
            uv.emplace_back(pixels[2*i], pixels[2*i+1]);
        }

        // IPPE accepts any coplanar point set, including a side tag.
        cv::PCA pca(cv::Mat(xyz).reshape(1), cv::Mat(), cv::PCA::DATA_AS_ROW);
        if (pca.eigenvalues.at<double>(1) < 1e-10) return 0;
        bool planar = pca.eigenvalues.at<double>(2) < 1e-10;
        cv::Vec3d r, t;
        if (count >= 8) {
            std::vector<int> inliers;
            if (!cv::solvePnPRansac(xyz, uv, k, distortion, r, t, false, 80, 3., .99, inliers,
                                    cv::SOLVEPNP_AP3P) ||
                inliers.size() < (size_t)std::max(6, count * 3 / 4)) return 0;
            auto all_xyz = xyz;
            auto all_uv = uv;
            xyz.clear();
            uv.clear();
            for (int i : inliers) {
                xyz.push_back(all_xyz[i]);
                uv.push_back(all_uv[i]);
            }
            // Removing outliers can leave a planar subset of a multi-face rig.
            pca = cv::PCA(cv::Mat(xyz).reshape(1), cv::Mat(), cv::PCA::DATA_AS_ROW);
            if (pca.eigenvalues.at<double>(1) < 1e-10) return 0;
            planar = pca.eigenvalues.at<double>(2) < 1e-10;
        }
        if (planar) {
            std::vector<cv::Mat> rotations, translations;
            cv::Mat errors;
            if (!cv::solvePnPGeneric(xyz, uv, k, distortion, rotations, translations,
                                     false, cv::SOLVEPNP_IPPE, cv::noArray(), cv::noArray(), errors)) return 0;
            r = rotations[0];
            t = translations[0];
            if (rotations.size() > 1 && errors.at<double>(1) - errors.at<double>(0) < 0.15) {
                cv::Matx33d first, second;
                cv::Rodrigues(rotations[0], first);
                cv::Rodrigues(rotations[1], second);
                if (cv::norm(first - second) > 0.18) return 0;
            }
        } else if (count < 8 && !cv::solvePnP(xyz, uv, k, distortion, r, t, false, cv::SOLVEPNP_SQPNP)) {
            return 0;
        }
        cv::solvePnPRefineLM(xyz, uv, k, distortion, r, t);
        std::vector<cv::Point2d> projected;
        cv::projectPoints(xyz, r, t, k, distortion, projected);
        cv::Matx33d rotation;
        cv::Rodrigues(r, rotation);
        double error = 0;
        for (size_t i = 0; i < xyz.size(); ++i) {
            if ((rotation * cv::Vec3d(xyz[i]) + t)[2] <= 0) return 0;
            auto difference = uv[i] - projected[i];
            error += difference.dot(difference);
        }
        if (!(std::sqrt(error / xyz.size()) <= 3.0)) return 0;
        for (int i = 0; i < 3; ++i) {
            output[i] = r[i];
            output[i+3] = t[i];
        }
        return 1;
    } catch (const cv::Exception&) {
        return 0;
    }
}

#ifdef __EMSCRIPTEN__
extern "C" int render_tags(unsigned char* output, int width, int height,
                           const double* tags, int count) {
    try {
        cv::Mat frame(height, width, CV_8UC4, output);
        frame.setTo(cv::Scalar(255, 255, 255, 255));
        auto dictionary = cv::aruco::getPredefinedDictionary(cv::aruco::DICT_APRILTAG_36h11);
        static std::map<int, cv::Mat> textures;
        const cv::Point2f black_boundary[] = {
            {11.5f, 11.5f}, {107.5f, 11.5f}, {107.5f, 107.5f}, {11.5f, 107.5f}
        };
        const std::vector<cv::Point2f> paper_boundary = {
            {0, 0}, {119, 0}, {119, 119}, {0, 119}
        };
        const cv::Rect image(0, 0, width, height);
        for (int i = 0; i < count; ++i, tags += 9) {
            const int id = static_cast<int>(tags[0]);
            if (id < 0 || id >= dictionary->bytesList.rows) return 0;
            cv::Point2f corners[4];
            for (int j = 0; j < 4; ++j) {
                const double x = tags[1 + 2*j], y = tags[2 + 2*j];
                if (!(std::abs(x) < 1e6 && std::abs(y) < 1e6)) return 0;
                corners[j] = cv::Point2f(x, y);
            }
            auto transform = cv::getPerspectiveTransform(black_boundary, corners);
            std::vector<cv::Point2f> projected_paper;
            cv::perspectiveTransform(paper_boundary, projected_paper, transform);
            if (std::any_of(projected_paper.begin(), projected_paper.end(), [](auto point) {
                return !(std::abs(point.x) < 1e6 && std::abs(point.y) < 1e6);
            })) continue;
            const cv::Rect area = cv::boundingRect(projected_paper) & image;
            if (area.empty()) continue;
            auto& texture = textures[id];
            if (texture.empty()) {
                cv::Mat marker;
                cv::aruco::drawMarker(dictionary, id, 96, marker);
                cv::copyMakeBorder(marker, marker, 12, 12, 12, 12, cv::BORDER_CONSTANT, 255);
                cv::cvtColor(marker, texture, cv::COLOR_GRAY2RGBA);
            }
            // Warp only the marker's visible rectangle rather than the whole frame.
            transform.row(0) -= area.x * transform.row(2);
            transform.row(1) -= area.y * transform.row(2);
            cv::warpPerspective(texture, frame(area), transform, area.size(),
                                cv::INTER_LINEAR, cv::BORDER_TRANSPARENT);
        }
        return 1;
    } catch (const cv::Exception&) {
        return 0;
    }
}
#endif

#ifndef __EMSCRIPTEN__
extern "C" int marker_image(int id, unsigned char* output) {
    try {
        cv::Mat pixels(96, 96, CV_8UC1, output);
        cv::aruco::drawMarker(cv::aruco::getPredefinedDictionary(cv::aruco::DICT_APRILTAG_36h11),
                              id, 96, pixels);
        return 1;
    } catch (const cv::Exception&) {
        return 0;
    }
}
#endif
