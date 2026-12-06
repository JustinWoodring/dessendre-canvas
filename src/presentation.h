#pragma once

#include <dessendre/dessendre.h>
#include <algorithm>
#include <array>
#include <limits>

namespace canvas {

inline constexpr float field_of_view = 50.f * PI / 180.f;

enum class Shape { box, sphere, cylinder };
struct Part { V3 at, size, color; Shape shape; };

template <std::size_t N>
struct Slide {
    Camera camera;
    std::array<V3, 2> controls;
    std::size_t control_count;
    float seconds;
    std::array<V3, N> offsets;
    std::array<bool, N> inspectable;
};

inline V3 lerp(V3 a, V3 b, float t) { return a + (b - a) * t; }

inline V3 path(V3 a, V3 b, const std::array<V3, 2>& controls, std::size_t count, float t) {
    if (count == 0) return lerp(a, b, t);
    const V3 left = lerp(a, controls[0], t);
    if (count == 1) return lerp(left, lerp(controls[0], b, t), t);
    const V3 middle = lerp(controls[0], controls[1], t);
    const V3 right = lerp(controls[1], b, t);
    return lerp(lerp(left, middle, t), lerp(middle, right, t), t);
}

template <std::size_t N, std::size_t S>
class Presentation {
public:
    explicit Presentation(const std::array<Slide<N>, S>& slides)
        : camera(slides[0].camera), offsets(slides[0].offsets), slides_(slides) {}

    Camera camera;
    std::array<V3, N> offsets;
    std::size_t index() const { return index_; }
    float progress() const { return progress_; }

    void go(std::size_t next, bool instant) {
        if (next >= S || (next == index_ && !instant)) return;
        if (instant) {
            index_ = next;
            settle();
            return;
        }
        const auto old = index_;
        const bool forward = next == old + 1;
        const bool back = next + 1 == old;
        const auto& travel = slides_[back ? old : next];
        control_count_ = progress_ == 1.f && (forward || back) ? travel.control_count : 0;
        controls_ = travel.controls;
        if (back && control_count_ == 2) std::swap(controls_[0], controls_[1]);
        duration_ = travel.seconds;
        start_camera_ = camera;
        start_offsets_ = offsets;
        index_ = next;
        progress_ = 0.f;
    }

    Camera advance(float seconds) {
        if (progress_ >= 1.f || seconds <= 0.f) return camera;
        progress_ += seconds / duration_;
        if (progress_ >= 1.f) {
            settle();
            return camera;
        }
        const float t = progress_ * progress_ * (3.f - 2.f * progress_);
        const auto& stop = slides_[index_];
        camera.pos = path(start_camera_.pos, stop.camera.pos, controls_, control_count_, t);
        camera.at = lerp(start_camera_.at, stop.camera.at, t);
        const V3 sight = camera.at - camera.pos;
        if (sight.x * sight.x + sight.z * sight.z < 1e-5f) {
            // Dessendre's camera uses y up. Retain a horizontal component if a path crosses its target.
            const V3 ahead = stop.camera.at - stop.camera.pos;
            camera.at = camera.pos + norm(V3{ahead.x, 0.f, ahead.z}) * .01f + V3{0.f, sight.y, 0.f};
        }
        for (std::size_t i = 0; i < N; ++i) offsets[i] = lerp(start_offsets_[i], stop.offsets[i], t);
        return camera;
    }

private:
    void settle() {
        camera = slides_[index_].camera;
        offsets = slides_[index_].offsets;
        progress_ = 1.f;
    }

    const std::array<Slide<N>, S>& slides_;
    Camera start_camera_{};
    std::array<V3, N> start_offsets_{};
    std::array<V3, 2> controls_{};
    std::size_t control_count_ = 0, index_ = 0;
    float duration_ = 1.f, progress_ = 1.f;
};

inline constexpr float miss = std::numeric_limits<float>::infinity();

// Intersect an axis-aligned primitive after scaling the ray into its unit space.
inline float hit(Shape shape, V3 start, V3 direction, V3 half_size) {
    const V3 scale{1.f / half_size.x, 1.f / half_size.y, 1.f / half_size.z};
    const V3 p = start * scale, d = direction * scale;
    if (shape == Shape::box) {
        float near = 0.f, far = miss;
        auto slab = [&](float x, float v) {
            if (std::fabs(v) < 1e-7f) return std::fabs(x) <= 1.f;
            const float a = (-1.f - x) / v, b = (1.f - x) / v;
            near = std::max(near, std::min(a, b));
            far = std::min(far, std::max(a, b));
            return near <= far;
        };
        return slab(p.x,d.x) && slab(p.y,d.y) && slab(p.z,d.z) ? near : miss;
    }
    const bool cylinder = shape == Shape::cylinder;
    const V3 side_p = cylinder ? V3{p.x,0,p.z} : p;
    const V3 side_d = cylinder ? V3{d.x,0,d.z} : d;
    const float a = dot(side_d, side_d), b = dot(side_p, side_d), c = dot(side_p, side_p) - 1.f;
    const float disc = b * b - a * c;
    float nearest = miss;
    if (a > 0.f && disc >= 0.f) {
        const float root = std::sqrt(disc);
        for (const float t : {(-b - root) / a, (-b + root) / a}) {
            if (t >= 0.f && (!cylinder || std::fabs(p.y + t * d.y) <= 1.f)) {
                nearest = t;
                break;
            }
        }
    }
    if (cylinder && std::fabs(d.y) > 1e-7f) {
        for (const float cap : {-1.f, 1.f}) {
            const float t = (cap - p.y) / d.y;
            const V3 radial = side_p + side_d * t;
            if (t >= 0.f && dot(radial, radial) <= 1.f) nearest = std::min(nearest, t);
        }
    }
    return nearest;
}

} // namespace canvas
