#pragma once

#include "presentation.h"
#include <fstream>

namespace canvas {

// Matches gltf_model.py's little-endian mesh and sampled affine transforms.
struct ModelVertex { V3 p, n; };
struct Affine { V3 x, y, z, at; };
struct ModelSurface {
    V3 color;
    float roughness, metal;
    V3 emissive;
    std::vector<ModelVertex> vertices;
};
struct ModelNode {
    std::vector<Affine> poses;
    std::vector<ModelSurface> surfaces;
};
struct AnimatedModel {
    std::vector<ModelNode> nodes;
    float duration = 0.f;
    std::size_t vertex_count = 0;

    bool load(const std::string& path) {
        static_assert(sizeof(Affine) == 48 && sizeof(ModelVertex) == 24);
        std::ifstream file(path, std::ios::binary);
        const auto read = [&file](auto* target, std::size_t count = 1) {
            return bool(file.read(reinterpret_cast<char*>(target), (std::streamsize)(count * sizeof(*target))));
        };
        uint32_t count = 0, frames = 0;
        if (!read(&count) || !read(&frames) || !read(&duration) || !count || count > 128 || !frames || frames > 1801)
            return false;
        nodes.resize(count);
        for (auto& node : nodes) {
            if (!read(&count) || !count || count > 32) return false;
            node.poses.resize(frames);
            if (!read(node.poses.data(), frames)) return false;
            node.surfaces.resize(count);
            for (auto& surface : node.surfaces) {
                if (!read(&surface.color) || !read(&surface.roughness) || !read(&surface.metal) ||
                    !read(&surface.emissive) || !read(&count) || count > 120000 - vertex_count) return false;
                surface.vertices.resize(count);
                if (!read(surface.vertices.data(), count)) return false;
                vertex_count += count;
            }
        }
        return file.peek() == std::char_traits<char>::eof();
    }

    void draw(MeshBuilder& mesh, V3 origin, V3 size, float seconds, const std::vector<int>& finishes) const {
        const std::size_t last = nodes.front().poses.size() - 1;
        const float frame = duration > 0.f ? std::fmod(seconds, duration) * (float)last / duration : 0.f;
        const std::size_t a = std::min((std::size_t)frame, last), b = std::min(a + 1, last);
        const float t = frame - (float)a;
        std::size_t finish = 0;
        for (const auto& node : nodes) {
            const auto& first = node.poses[a];
            const auto& second = node.poses[b];
            const V3 x = lerp(first.x, second.x, t) * size;
            const V3 y = lerp(first.y, second.y, t) * size;
            const V3 z = lerp(first.z, second.z, t) * size;
            const V3 at = origin + lerp(first.at, second.at, t) * size;
            const V3 nx = cross(y, z), ny = cross(z, x), nz = cross(x, y);
            const float sign = dot(x, nx) < 0.f ? -1.f : 1.f;
            for (const auto& surface : node.surfaces) {
                const float id = (float)finishes[finish++];
                for (const auto& v : surface.vertices) {
                    const V3 p = at + x*v.p.x + y*v.p.y + z*v.p.z;
                    const V3 n = (nx*v.n.x + ny*v.n.y + nz*v.n.z) * sign;
                    mesh.vert(p, n, 0.f, 0.f, id);
                }
            }
        }
    }
};

} // namespace canvas
