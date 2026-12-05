#include "scale.hpp"

#include <chrono>
#include <iomanip>
#include <iostream>
#include <random>
#include <string_view>

using video_scale::Bilinear;
using video_scale::Pixel;

namespace {

struct Shape {
    int source_width;
    int source_height;
    int width;
    int height;
};

std::vector<Pixel> patterned_frame(const Shape& shape, std::uint32_t seed) {
    std::mt19937 random(seed);
    std::vector<Pixel> result(std::size_t(shape.source_width) * shape.source_height);
    for (auto& pixel : result) {
        const std::uint32_t bits = random();
        const auto alpha = std::uint8_t(bits >> 24);
        for (unsigned channel = 0; channel < 3; ++channel) {
            pixel[channel] = std::uint8_t((std::uint8_t(bits >> (channel * 8)) * alpha + 127) / 255);
        }
        pixel[3] = alpha;
    }
    return result;
}

void verify_shapes() {
    constexpr std::array shapes{
        Shape{1280, 720, 1120, 630}, Shape{1920, 1080, 960, 540},
        Shape{360, 240, 721, 481}, Shape{71, 53, 41, 33},
        Shape{31, 11, 31, 11}, Shape{1, 1, 37, 21},
        Shape{3, 7, 1, 13}, Shape{9, 1, 3, 9},
    };
    for (const Shape& shape : shapes) {
        Bilinear filter(shape.source_width, shape.source_height, shape.width, shape.height);
        std::vector<Pixel> expected(std::size_t(shape.width) * shape.height);
        std::vector<Pixel> actual(expected.size());
        for (std::uint32_t frame = 0; frame < 6; ++frame) {
            auto input = patterned_frame(shape, frame);
            filter.direct(input, expected);
            filter.cached(input, actual);
            if (expected != actual ||
                (shape.source_width == shape.width && shape.source_height == shape.height && input != actual)) {
                throw std::runtime_error("Pixel equivalence failed");
            }
        }
    }
    Bilinear average(2, 2, 1, 1);
    const std::array input{Pixel{0, 0, 0, 255}, Pixel{100, 100, 100, 255},
                           Pixel{200, 200, 200, 255}, Pixel{100, 100, 100, 255}};
    std::array<Pixel, 1> result{};
    average.cached(input, result);
    if (result[0] != Pixel{100, 100, 100, 255}) {
        throw std::runtime_error("Pixel-center interpolation check failed");
    }
}

double milliseconds(auto&& operation) {
    const auto start = std::chrono::steady_clock::now();
    operation();
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count();
}

void print_values(std::string_view name, std::span<const double> data) {
    std::cout << ",\"" << name << "\":[";
    for (std::size_t i = 0; i < data.size(); ++i) {
        if (i) {
            std::cout << ',';
        }
        std::cout << data[i];
    }
    std::cout << ']';
}

void bench() {
    constexpr Shape shape{1280, 720, 1120, 630};
    constexpr int trials = 12;
    Bilinear filter(shape.source_width, shape.source_height, shape.width, shape.height);
    std::array inputs{patterned_frame(shape, 101), patterned_frame(shape, 102),
                      patterned_frame(shape, 103), patterned_frame(shape, 104)};
    std::vector<Pixel> reference(std::size_t(shape.width) * shape.height);
    std::vector<Pixel> cached(reference.size());
    std::array<double, trials> base_ms{}, cached_ms{};
    for (const auto& frame : inputs) {
        filter.direct(frame, reference);
        filter.cached(frame, cached);
        if (reference != cached) {
            throw std::runtime_error("Warm-up pixel equivalence failed");
        }
    }
    for (int pair = 0; pair < trials; ++pair) {
        const auto& input = inputs[pair % inputs.size()];
        auto direct_trial = [&] { base_ms[pair] = milliseconds([&] { filter.direct(input, reference); }); };
        auto cached_trial = [&] { cached_ms[pair] = milliseconds([&] { filter.cached(input, cached); }); };
        if (pair % 2 == 0) {
            direct_trial();
            cached_trial();
        } else {
            cached_trial();
            direct_trial();
        }
        if (reference != cached) {
            throw std::runtime_error("Timed pixel equivalence failed");
        }
    }
    std::cout << std::fixed << std::setprecision(6)
              << "{\"status\":\"PASS\",\"verified_pairs\":" << trials
              << ",\"working_bytes\":" << filter.working_bytes()
              << ",\"source_size\":[1280,720],\"destination_size\":[1120,630]";
    print_values("direct_ms", base_ms);
    print_values("cached_ms", cached_ms);
    std::cout << "}\n";
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const std::string_view mode = argc == 2 ? argv[1] : "";
        if (mode != "--check" && mode != "--bench") {
            std::cerr << "Usage: video-scale --check | --bench\n";
            return 2;
        }
        verify_shapes();
        if (mode == "--bench") {
            bench();
        } else {
            std::cout << "{\"status\":\"PASS\",\"verified_frames\":48,\"known_average\":true}\n";
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
