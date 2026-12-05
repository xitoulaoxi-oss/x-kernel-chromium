#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstring>
#include <span>
#include <stdexcept>
#include <vector>

#if defined(__aarch64__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#include <arm_neon.h>
#endif

namespace video_scale {

using Pixel = std::array<std::uint8_t, 4>;
using Horizontal = std::array<std::uint16_t, 4>;

struct AxisSample {
    int low;
    int high;
    int weight;
};

class Bilinear {
public:
    Bilinear(int source_width, int source_height, int width, int height)
        : x_(axis(source_width, width)), y_(axis(source_height, height)),
          source_width_(source_width), input_size_(std::size_t(source_width) * source_height),
          output_size_(std::size_t(width) * height),
          rows_{std::vector<Horizontal>(width), std::vector<Horizontal>(width)} {}

    // Both paths use the same sampling geometry and rounding.
    void direct(std::span<const Pixel> input, std::span<Pixel> output) const {
        check_sizes(input, output);
        for (std::size_t y = 0; y < y_.size(); ++y) {
            auto top = source_row(input, y_[y].low);
            auto bottom = source_row(input, y_[y].high);
            auto dst = output.subspan(y * x_.size(), x_.size());
            for (std::size_t x = 0; x < x_.size(); ++x) {
                dst[x] = vertical(horizontal(top, x_[x]), horizontal(bottom, x_[x]), y_[y].weight);
            }
        }
    }

    void cached(std::span<const Pixel> input, std::span<Pixel> output) {
        check_sizes(input, output);
        std::array<int, 2> row_indices{-1, -1};
        for (std::size_t y = 0; y < y_.size(); ++y) {
            const int top = load_row(input, row_indices, y_[y].low, -1);
            const int bottom = load_row(input, row_indices, y_[y].high, top);
            auto dst = output.subspan(y * x_.size(), x_.size());
            blend_row(dst, rows_[top], rows_[bottom], y_[y].weight);
        }
    }

    std::size_t working_bytes() const {
        return (x_.size() + y_.size()) * sizeof(AxisSample) + 2 * x_.size() * sizeof(Horizontal);
    }

private:
    static std::vector<AxisSample> axis(int source, int dest) {
        if (source < 1 || dest < 1 || source > 16384 || dest > 16384) {
            throw std::invalid_argument("Axis length must be between 1 and 16384");
        }
        std::vector<AxisSample> result;
        result.reserve(dest);
        for (int position = 0; position < dest; ++position) {
            const int fixed = int((std::int64_t(2 * position + 1) * source * 32768 + dest / 2) / dest) - 32768;
            const int lo = fixed >> 16;
            result.push_back({std::clamp(lo, 0, source - 1), std::clamp(lo + 1, 0, source - 1),
                              (fixed & 65535) - 32768});
        }
        return result;
    }

    static int rounded_q15(int weight, int difference) {
        return (weight * difference + 16384) >> 15;
    }

    static Horizontal horizontal(std::span<const Pixel> row, AxisSample sample) {
        const auto& left = row[sample.low];
        const auto& right = row[sample.high];
        Horizontal result;
        for (std::size_t c = 0; c < result.size(); ++c) {
            const int blend = (left[c] + right[c]) * 128
                            + rounded_q15(sample.weight, (right[c] - left[c]) * 128);
            result[c] = std::uint16_t((blend + 1) >> 1);
        }
        return result;
    }

    static Pixel vertical(const Horizontal& top, const Horizontal& bottom, int weight) {
        Pixel result;
        for (std::size_t c = 0; c < result.size(); ++c) {
            const int blend = top[c] + bottom[c] + rounded_q15(weight, bottom[c] - top[c]);
            result[c] = std::uint8_t((blend + 128) >> 8);
        }
        return result;
    }

    static Horizontal cached_horizontal(std::span<const Pixel> row, AxisSample sample) {
#if defined(__aarch64__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
        std::uint32_t left, right;
        std::memcpy(&left, row[sample.low].data(), sizeof(left));
        std::memcpy(&right, row[sample.high].data(), sizeof(right));
        const auto channels = vmovl_u8(vcreate_u8((std::uint64_t(right) << 32) | left));
        const auto lo = vget_low_u16(channels);
        const auto hi = vget_high_u16(channels);
        const auto difference = vreinterpret_s16_u16(vshl_n_u16(vsub_u16(hi, lo), 7));
        const auto correction = vqrdmulh_n_s16(difference, std::int16_t(sample.weight));
        const auto sum = vshl_n_u16(vadd_u16(lo, hi), 7);
        Horizontal result;
        vst1_u16(result.data(), vrshr_n_u16(vadd_u16(sum, vreinterpret_u16_s16(correction)), 1));
        return result;
#else
        return horizontal(row, sample);
#endif
    }

    static void blend_row(std::span<Pixel> output, std::span<const Horizontal> top,
                          std::span<const Horizontal> bottom, int weight) {
        std::size_t x = 0;
#if defined(__aarch64__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
        for (; x + 1 < output.size(); x += 2) {
            uint16x8_t above, below;
            std::memcpy(&above, top.data() + x, sizeof(above));
            std::memcpy(&below, bottom.data() + x, sizeof(below));
            const auto difference = vreinterpretq_s16_u16(vsubq_u16(below, above));
            const auto correction = vqrdmulhq_n_s16(difference, std::int16_t(weight));
            const auto sum = vaddq_u16(vaddq_u16(above, below), vreinterpretq_u16_s16(correction));
            const auto channels = vrshrn_n_u16(sum, 8);
            std::memcpy(output.data() + x, &channels, sizeof(channels));
        }
#endif
        for (; x < output.size(); ++x) {
            output[x] = vertical(top[x], bottom[x], weight);
        }
    }

    std::span<const Pixel> source_row(std::span<const Pixel> input, int y) const {
        return input.subspan(std::size_t(y) * source_width_, source_width_);
    }

    int load_row(std::span<const Pixel> input, std::array<int, 2>& indices, int y, int preserve) {
        for (int slot = 0; slot < 2; ++slot) {
            if (indices[slot] == y) {
                return slot;
            }
        }
        const int slot = preserve == 0 ? 1 : 0;
        auto row = source_row(input, y);
        for (std::size_t x = 0; x < x_.size(); ++x) {
            rows_[slot][x] = cached_horizontal(row, x_[x]);
        }
        indices[slot] = y;
        return slot;
    }

    void check_sizes(std::span<const Pixel> input, std::span<Pixel> output) const {
        if (input.size() != input_size_ || output.size() != output_size_) {
            throw std::invalid_argument("Buffer size does not match its frame dimensions");
        }
    }

    std::vector<AxisSample> x_;
    std::vector<AxisSample> y_;
    int source_width_;
    std::size_t input_size_;
    std::size_t output_size_;
    std::array<std::vector<Horizontal>, 2> rows_;
};

}  // namespace video_scale
