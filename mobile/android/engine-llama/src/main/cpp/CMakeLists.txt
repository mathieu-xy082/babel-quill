cmake_minimum_required(VERSION 3.22.1)
project(babel_quill_llama LANGUAGES C CXX)

if(ANDROID AND NOT ANDROID_ABI STREQUAL "arm64-v8a")
    message(FATAL_ERROR "Babel Quill Mobile supports only arm64-v8a")
endif()
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(CMAKE_C_VISIBILITY_PRESET hidden)
set(CMAKE_CXX_VISIBILITY_PRESET hidden)
set(CMAKE_VISIBILITY_INLINES_HIDDEN ON)
set(GGML_CPU_ARM_ARCH armv8-a CACHE STRING "Baseline AArch64" FORCE)
foreach(option BUILD_SHARED_LIBS GGML_NATIVE GGML_BACKEND_DL GGML_CPU_ALL_VARIANTS
        GGML_OPENMP GGML_BLAS GGML_ACCELERATE GGML_METAL GGML_VULKAN GGML_CUDA
        GGML_HIP GGML_SYCL GGML_OPENCL GGML_WEBGPU GGML_HEXAGON GGML_RPC GGML_CPU_KLEIDIAI
        GGML_LLAMAFILE LLAMA_BUILD_COMMON LLAMA_BUILD_TESTS LLAMA_BUILD_TOOLS
        LLAMA_BUILD_EXAMPLES LLAMA_BUILD_SERVER LLAMA_BUILD_APP LLAMA_BUILD_UI)
    set(${option} OFF CACHE BOOL "Babel Quill CPU-only build" FORCE)
endforeach()

include(FetchContent)
set(LLAMA_REVISION 1579b02545274244eb159d204218d8dfab37baf0)
FetchContent_Declare(llama_cpp
    URL "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/${LLAMA_REVISION}"
    URL_HASH SHA256=4dbb399c78926173db017bf6305c2293193d6701def327ecb886790ec8016862)
set(LLAMA_BUILD_NUMBER 12977 CACHE STRING "Pinned upstream build" FORCE)
set(LLAMA_BUILD_COMMIT ${LLAMA_REVISION} CACHE STRING "Pinned upstream revision" FORCE)
FetchContent_MakeAvailable(llama_cpp)

add_library(babel_quill_llama SHARED bridge.cpp)
target_compile_features(babel_quill_llama PRIVATE cxx_std_17)
target_compile_definitions(babel_quill_llama PRIVATE BQ_LLAMA_REVISION="${LLAMA_REVISION}")
target_link_libraries(babel_quill_llama PRIVATE llama)
if(ANDROID)
    target_link_options(babel_quill_llama PRIVATE -Wl,-z,max-page-size=16384 -Wl,--exclude-libs,ALL)
else()
    find_package(JNI REQUIRED)
    target_include_directories(babel_quill_llama PRIVATE ${JNI_INCLUDE_DIRS})
endif()
