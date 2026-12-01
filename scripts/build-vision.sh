#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
version=4.5.4
mkdir -p build/vendor
for project in opencv opencv_contrib; do
    if [ ! -d "build/vendor/$project-$version" ]; then
        archive="build/vendor/$project-$version.tar.gz"
        curl -fL "https://codeload.github.com/opencv/$project/tar.gz/refs/tags/$version" -o "$archive"
        tar xzf "$archive" -C build/vendor
    fi
done
emcmake cmake -S "build/vendor/opencv-$version" -B build/cv-wasm -G Ninja \
    -DOPENCV_EXTRA_MODULES_PATH="$PWD/build/vendor/opencv_contrib-$version/modules" \
    -DCMAKE_BUILD_TYPE=Release -DBUILD_LIST=aruco,calib3d -DBUILD_SHARED_LIBS=OFF \
    -DBUILD_TESTS=OFF -DBUILD_PERF_TESTS=OFF -DBUILD_EXAMPLES=OFF -DBUILD_opencv_apps=OFF \
    -DWITH_IPP=OFF -DWITH_ITT=OFF -DWITH_OPENCL=OFF -DWITH_PTHREADS_PF=OFF \
    -DWITH_LAPACK=OFF -DCV_ENABLE_INTRINSICS=OFF -DBUILD_WITH_SIMD_INTRINSICS=OFF \
    -DCMAKE_CXX_FLAGS="-fexceptions" -DCPU_BASELINE="" -DCPU_DISPATCH=""
cmake --build build/cv-wasm --target opencv_aruco -j "${JOBS:-4}"
em++ -O3 -fexceptions vision/bridge.cpp -Ibuild/cv-wasm \
    $(for module in core imgproc calib3d features2d flann; do echo "-Ibuild/vendor/opencv-$version/modules/$module/include"; done) \
    -I"build/vendor/opencv_contrib-$version/modules/aruco/include" -Lbuild/cv-wasm/lib \
    -lopencv_aruco -lopencv_calib3d -lopencv_features2d -lopencv_imgproc -lopencv_flann -lopencv_core \
    -Lbuild/cv-wasm/3rdparty/lib -lzlib \
    -sDISABLE_EXCEPTION_CATCHING=0 -sALLOW_MEMORY_GROWTH=1 -sMODULARIZE=1 -sEXPORT_NAME=createVision \
    -sEXPORT_ES6=1 -sENVIRONMENT=web,worker -sEXPORTED_FUNCTIONS=_detect_tags,_fit_pose,_render_tags,_malloc,_free \
    -o web/vision.js
