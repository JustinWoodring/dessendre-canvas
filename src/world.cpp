#include "model.h"
#include <cmath>
#include <optional>
#ifdef __EMSCRIPTEN__
#include <emscripten.h>
#endif

namespace canvas {
#include "deck_data.h"

namespace {
using Stop = Slide<part_count, panel_max>;
Presentation presentation(slides);
struct PartPose { V3 at, size; };
struct PanelPose { V3 at; V2 size; };
std::array<std::optional<PartPose>, part_count> part_edits;
std::array<std::optional<PanelPose>, panel_max> panel_edits;
constexpr float floor_limit = 105.f, floor_depth = .18f;
struct Piece {
    MeshBuilder mesh;
    int original = 0, highlighted = 0;
    std::vector<int> model_normal, model_highlighted;
};
std::array<Piece, part_count> pieces;
std::array<AnimatedModel, model_files.size()> models;
std::size_t emit_capacity = 0;
std::array<int, panel_count> panel_faces;
int selected = -1, floor_mat = 0, grid_mat = 0;
int demo_part = -1;
bool reduced_motion = false;
float demo_still = 0.f;
std::optional<float> demo_started;
int accent_light = -1;
float fitted_fov = field_of_view;
Zone studio{{-14.f,-.3f,-22.f},{14.f,6.f,10.f},"Canvas","canvas",1.6f};

void white(float, float, float* rgba) {
    rgba[0] = rgba[1] = rgba[2] = rgba[3] = 1.f;
}

int material(const char* name, V3 color, float roughness, float metal, float emission, int source = -1) {
    MatDef paint;
    paint.name = name;
    if (source < 0) paint.synth = {white,nullptr,nullptr,nullptr,2,2,false};
    paint.textureSource = source;
    paint.mode = emission ? MM_EMISSIVE : MM_SURF;
    paint.tint = color;
    paint.rough = roughness;
    paint.metal = metal;
    paint.emis = emission;
    return matRegister(paint);
}

bool prepare(World& world, const char* asset_root) {
    floor_mat = material("studio floor", {.032f,.046f,.065f}, .92f, 0.f, .04f);
    grid_mat = material("studio grid", {.057f,.084f,.12f}, .9f, 0.f, .1f, floor_mat);
    for (std::size_t i = 0; i < models.size(); ++i) {
        if (!models[i].load(std::string(asset_root) + "/" + model_files[i])) return false;
    }
    emit_capacity = 6 * panel_max;
    for (std::size_t i = 0; i < part_count; ++i) {
        const auto& part = parts[i];
        auto& piece = pieces[i];
        if (part.model >= 0) {
            const auto& model = models[(std::size_t)part.model];
            for (const auto& node : model.nodes) for (const auto& surface : node.surfaces) {
                const V3 tint = surface.color * part.color;
                const float emission = std::max({surface.emissive.x, surface.emissive.y, surface.emissive.z});
                piece.model_normal.push_back(material("glTF finish", tint, surface.roughness, surface.metal,
                    emission, floor_mat));
                piece.model_highlighted.push_back(material("selected glTF", lerp(tint, {1.f,.88f,.55f}, .24f),
                    surface.roughness, surface.metal, std::max(emission, .45f), floor_mat));
            }
            emit_capacity += model.vertex_count;
            continue;
        }
        piece.original = material("exhibit finish", part.color, .42f, .08f, .12f, floor_mat);
        piece.highlighted = material("selected exhibit", lerp(part.color, {1.f,.88f,.55f}, .24f), .35f, .05f, .55f, floor_mat);
        const auto half = part.size * .5f;
        switch (part.shape) {
            case Shape::box: piece.mesh.box(-half, half, piece.original); break;
            case Shape::sphere: piece.mesh.ellipsoid({}, half, 10, 20, piece.original); break;
            case Shape::cylinder: piece.mesh.cyl({0.f,-half.y,0.f}, half.x, part.size.y, 28, piece.original); break;
            case Shape::gltf: break;
        }
        emit_capacity += piece.mesh.v.size();
    }
    for (std::size_t i = 0; i < panel_count; ++i) {
        // A panel shows its texture as drawn: no light falls on it, and its transparent edges cut out.
        MatDef face;
        face.name = std::string("panel ") + panel_files[i];
        face.albedoFile = panel_files[i];
        face.proj = PR_UV;
        face.mode = MM_UNLIT;
        face.emis = 1.f;
        face.alphaCoverage = true;
        panel_faces[i] = matRegister(face);
    }
    (void)dessendre::add_light(world, {.col={.97f,.89f,.77f},.intensity=3.0f,.dynamic=true,.shadow=0,
        .directional=true,.dir=norm(V3{-3.f,6.f,4.f}),.name="warm key"});
    (void)dessendre::add_light(world, {.col={.41f,.66f,1.f},.intensity=1.6f,.dynamic=true,
        .directional=true,.dir=norm(V3{5.f,3.f,-3.f}),.name="cool rim"});
    const auto& light = slides.front().light;
    accent_light = dessendre::add_light(world, {.pos=light.at,.col=light.color,.radius=5.f,
        .intensity=light.intensity,.dynamic=true,.name="presentation accent"}).value_or(-1);
    return true;
}

void static_stage(MeshBuilder& mesh) {
    mesh.box({-floor_limit,-floor_depth,-floor_limit},{floor_limit,0.f,floor_limit},floor_mat);
    // Faint, metre-spaced reference lines make camera movement and depth apparent.
    for (int i = -24; i <= 24; ++i) {
        const float p = (float)i;
        const float width = i % 4 == 0 ? .018f : .007f;
        mesh.quad({p-width,.003f,-24.f},{p+width,.003f,-24.f},{p+width,.003f,24.f},{p-width,.003f,24.f},
                  {0,1,0},0,0,1,1,grid_mat);
        mesh.quad({-24.f,.003f,p-width},{24.f,.003f,p-width},{24.f,.003f,p+width},{-24.f,.003f,p+width},
                  {0,1,0},0,0,1,1,grid_mat);
    }
}

PartPose part_pose(std::size_t i) {
    if (part_edits[i]) return *part_edits[i];
    return {parts[i].at + presentation.offsets[i], parts[i].size};
}

PanelStop panel_pose(const Stop& slide, std::size_t i) {
    PanelStop pose = slide.panels[i];
    if (const auto& edit = panel_edits[i]) {
        pose.at = edit->at;
        pose.size = edit->size;
    }
    return pose;
}

V3 panel_outward(const PanelStop& stop, V3 eye) {
    return norm(stop.toward_camera ? eye - stop.at : stop.face);
}

V3 panel_across(V3 outward) {
    return norm(cross(std::fabs(outward.y) > .985f ? V3{0,0,1} : V3{0,1,0}, outward));
}

// One panel as two triangles. The engine draws every surface from both sides, so a panel turned
// away from the camera is left out rather than shown mirrored.
void panel_quad(MeshBuilder& mesh, const PanelStop& stop, V3 eye, float presence) {
    const V3 outward = panel_outward(stop, eye);
    const V3 to_eye = eye - stop.at;
    if (presence <= 0.f || (!stop.toward_camera && dot(outward, to_eye) <= 0.f)) return;
    const V3 across = panel_across(outward);
    const V3 upward = cross(outward, across);
    const V3 wide = across * (stop.size.x * .5f * presence), tall = upward * (stop.size.y * .5f * presence);
    // Texture v = 0 is the top row of the image.
    mesh.quad(stop.at - wide - tall, stop.at + wide - tall, stop.at + wide + tall, stop.at - wide + tall,
              outward,0,1,1,0,panel_faces[stop.panel]);
}

const PanelStop* shown(const Stop& stop, std::size_t panel) {
    for (std::size_t i = 0; i < stop.panel_count; ++i)
        if (stop.panels[i].panel == panel) return &stop.panels[i];
    return nullptr;
}

// A panel both stops show travels with the camera. The rest of the old stop's panels fold away as
// the camera sets off, and the new stop's unfold as it arrives.
void draw_panels(MeshBuilder& mesh) {
    const Stop& arrived = slides[presentation.index()];
    const std::size_t left = presentation.from();
    const bool travelling = left != presentation.index();
    const float t = presentation.blend();
    for (std::size_t i = 0; i < arrived.panel_count; ++i) {
        PanelStop pose = panel_pose(arrived, i);
        float presence = ease((t - .5f) * 2.5f);
        if (const PanelStop* before = travelling ? shown(slides[left], pose.panel) : nullptr) {
            pose.at = lerp(before->at, pose.at, t);
            pose.size = {mixf(before->size.x, pose.size.x, t), mixf(before->size.y, pose.size.y, t)};
            if (!pose.toward_camera && !before->toward_camera) pose.face = norm(lerp(before->face, pose.face, t));
            pose.toward_camera = pose.toward_camera && before->toward_camera;
            presence = 1.f;
        }
        panel_quad(mesh, pose, presentation.camera.pos, presence);
    }
    if (travelling) {
        const Stop& departed = slides[left];
        for (std::size_t i = 0; i < departed.panel_count; ++i)
            if (!shown(arrived, departed.panels[i].panel))
                panel_quad(mesh, departed.panels[i], presentation.camera.pos, 1.f - ease(t * 2.5f));
    }
}

void draw_exhibits(MeshBuilder& mesh, float time, float, const DynState&, DynRanges& range) {
    mesh.reserve(emit_capacity);
    float demo_time = 0.f;
    if (demo_part >= 0 && !reduced_motion && presentation.progress() == 1.f) {
        // Anchor the loop to the first rendered frame at rest, not to the start of travel.
        if (!demo_started) demo_started = time;
        demo_time = time - *demo_started;
    }
    for (std::size_t i = 0; i < part_count; ++i) {
        const auto& part = parts[i];
        const auto& edit = part_edits[i];
        const V3 offset = edit ? edit->at : part.at + presentation.offsets[i];
        const V3& size = edit ? edit->size : part.size;
        const auto& piece = pieces[i];
        const bool highlighted = selected == (int)i;
        if (part.model >= 0) {
            const bool is_demo = demo_part == (int)i;
            const float seconds = reduced_motion ? (is_demo ? demo_still : 0.f) : (is_demo ? demo_time : time);
            models[(std::size_t)part.model].draw(mesh, offset, size, seconds,
                highlighted ? piece.model_highlighted : piece.model_normal);
            continue;
        }
        const float material_id = (float)(highlighted ? piece.highlighted : piece.original);
        if (!edit || (size.x == part.size.x && size.y == part.size.y && size.z == part.size.z)) {
            for (const auto& v : piece.mesh.v)
                mesh.v.push_back({v.px+offset.x,v.py+offset.y,v.pz+offset.z,v.nx,v.ny,v.nz,v.u,v.v,material_id});
        } else {
            const V3 scale{size.x / part.size.x, size.y / part.size.y, size.z / part.size.z};
            const V3 inverse{part.size.x / size.x, part.size.y / size.y, part.size.z / size.z};
            for (const auto& v : piece.mesh.v) {
                const V3 p = V3{v.px,v.py,v.pz} * scale + offset;
                const V3 n = norm(V3{v.nx,v.ny,v.nz} * inverse);
                mesh.v.push_back({p.x,p.y,p.z,n.x,n.y,n.z,v.u,v.v,material_id});
            }
        }
    }
    range.cast = (int)mesh.v.size();
    draw_panels(mesh);
    range.cards = range.blend = (int)mesh.v.size();
}

#ifdef __EMSCRIPTEN__
V3 pick_ray(float x, float y, float aspect) {
    const Camera& camera = presentation.camera;
    const V3 front = norm(camera.at - camera.pos);
    const V3 right = norm(cross(front, V3{0,1,0}));
    const V3 up = cross(right, front);
    const float f = std::tan(fitted_fov * .5f);
    return front + right * (x * f * aspect) + up * (y * f);
}

// hit() reports a zero entry point inside a box. For occlusion use the next surface instead.
float surface_hit(Shape shape, V3 start, V3 ray, V3 half_size) {
    const float entry = hit(shape, start, ray, half_size);
    if (entry != 0.f || (shape != Shape::box && shape != Shape::gltf)) return entry;
    const auto exit = [](float p, float d, float h) {
        return d == 0.f ? miss : (std::copysign(h, d) - p) / d;
    };
    return std::min({exit(start.x, ray.x, half_size.x), exit(start.y, ray.y, half_size.y),
                     exit(start.z, ray.z, half_size.z)});
}

float panel_hit(const PanelStop& panel, V3 eye, V3 ray) {
    const V3 outward = panel_outward(panel, eye);
    const V3 to_eye = eye - panel.at;
    const float facing = dot(outward, to_eye), approach = dot(outward, ray);
    if (!(facing > 0.f && approach < 0.f && panel.size.x > 0.f && panel.size.y > 0.f)) return miss;
    const float t = -facing / approach;
    if (!(t > 0.f && std::isfinite(t))) return miss;
    const V3 across = panel_across(outward), upward = cross(outward, across);
    const V3 where = to_eye + ray * t;
    return std::fabs(dot(where, across)) <= panel.size.x * .5f &&
           std::fabs(dot(where, upward)) <= panel.size.y * .5f ? t : miss;
}

bool finite(V3 value) {
    return std::isfinite(value.x) && std::isfinite(value.y) && std::isfinite(value.z);
}

bool editable(int kind, int index) {
    return presentation.progress() == 1.f && index >= 0 &&
           ((kind == 0 && (std::size_t)index < part_count) ||
            (kind == 1 && (std::size_t)index < slides[presentation.index()].panel_count));
}
#endif
}

#ifdef __EMSCRIPTEN__
extern "C" {
EMSCRIPTEN_KEEPALIVE void canvas_goto(int next, int instant) {
    if (next < 0 || next >= (int)slide_count) return;
    if ((std::size_t)next != presentation.index()) {
        selected = -1;
        demo_started.reset();
        part_edits.fill(std::nullopt);
        panel_edits.fill(std::nullopt);
    }
    presentation.go((std::size_t)next, instant != 0);
}

EMSCRIPTEN_KEEPALIVE void canvas_set_demo(int part, float still) {
    const int target = part >= 0 && part < (int)part_count && parts[part].model >= 0 ? part : -1;
    if (target < 0 || !std::isfinite(still)) still = 0.f;
    else {
        const auto& model = models[(std::size_t)parts[target].model];
        still = std::clamp(still, 0.f, std::nextafter(model.duration, 0.f));
    }
    if (target == demo_part && still == demo_still) return;
    demo_part = target;
    demo_still = still;
    demo_started.reset();
}

EMSCRIPTEN_KEEPALIVE void canvas_set_reduced_motion(int reduced) {
    const bool enabled = reduced != 0;
    if (reduced_motion == enabled) return;
    reduced_motion = enabled;
    demo_started.reset();
    if (enabled && presentation.progress() != 1.f) presentation.go(presentation.index(), true);
}

EMSCRIPTEN_KEEPALIVE void canvas_replay() {
    if (demo_part >= 0 && !reduced_motion) demo_started.reset();
}

EMSCRIPTEN_KEEPALIVE void canvas_select(int part) {
    selected = part >= 0 && part < (int)part_count && slides[presentation.index()].inspectable[part] ? part : -1;
}

EMSCRIPTEN_KEEPALIVE int canvas_pick(float x, float y, float aspect) {
    const V3 eye = presentation.camera.pos;
    const V3 ray = pick_ray(x, y, aspect);
    int best = -1;
    float nearest = miss;
    for (std::size_t i = 0; i < part_count; ++i) {
        const auto& part = parts[i];
        const auto [at, size] = part_pose(i);
        const float t = hit(part.shape, eye - at, ray, size * .5f);
        if (t < nearest) { nearest = t; best = (int)i; }
    }
    return best >= 0 && slides[presentation.index()].inspectable[best] ? best : -1;
}

EMSCRIPTEN_KEEPALIVE int canvas_editor_pick(float x, float y, float aspect) {
    if (presentation.progress() != 1.f || !std::isfinite(x) || !std::isfinite(y) ||
        !std::isfinite(aspect) || aspect <= 0.f) return -1;
    const V3 eye = presentation.camera.pos;
    const V3 ray = pick_ray(x, y, aspect);
    if (!finite(ray)) return -1;
    const float floor = surface_hit(Shape::box, eye + V3{0.f,floor_depth * .5f,0.f}, ray,
                                    {floor_limit, floor_depth * .5f, floor_limit});
    float nearest = floor > 0.f ? floor : miss;
    int best = -1;
    for (std::size_t i = 0; i < part_count; ++i) {
        const auto [at, size] = part_pose(i);
        const float t = surface_hit(parts[i].shape, eye - at, ray, size * .5f);
        if (t > 0.f && t < nearest) { nearest = t; best = (int)i; }
    }
    const Stop& slide = slides[presentation.index()];
    for (std::size_t i = 0; i < slide.panel_count; ++i) {
        const float t = panel_hit(panel_pose(slide, i), eye, ray);
        if (t < nearest) { nearest = t; best = -2 - (int)i; }
    }
    return best;
}

EMSCRIPTEN_KEEPALIVE float canvas_editor_read(int kind, int index, int component) {
    constexpr float invalid = std::numeric_limits<float>::quiet_NaN();
    if (!editable(kind, index) || component < 0 || component > 8) return invalid;
    const auto axis = [](V3 v, int i) { return i == 0 ? v.x : i == 1 ? v.y : v.z; };
    if (kind == 0) {
        const auto [at, size] = part_pose(index);
        if (component < 3) return axis(at, component);
        return component < 6 ? axis(size, component - 3) : invalid;
    }
    const auto panel = panel_pose(slides[presentation.index()], index);
    if (component < 3) return axis(panel.at, component);
    if (component < 6) return component == 3 ? panel.size.x : component == 4 ? panel.size.y : 0.f;
    const V3 outward = panel_outward(panel, presentation.camera.pos);
    return dot(outward, outward) > 0.f ? axis(outward, component - 6) : invalid;
}

EMSCRIPTEN_KEEPALIVE void canvas_editor_update(int kind, int index, float x, float y, float z,
                                              float a, float b, float c) {
    const V3 at{x,y,z};
    if (!editable(kind, index) || !finite(at)) return;
    if (kind == 0) {
        const V3 size{a,b,c};
        if (!finite(size) || std::min({a,b,c}) < .02f || std::max({a,b,c}) > 40.f) return;
        part_edits[index] = PartPose{at, size};
    } else {
        const V2 base = slides[presentation.index()].panels[index].size;
        const V2 size{base.x * a, base.y * a};
        if (!(size.x > 0.f && size.y > 0.f && std::isfinite(size.x) && std::isfinite(size.y))) return;
        panel_edits[index] = PanelPose{at, size};
    }
}

EMSCRIPTEN_KEEPALIVE float canvas_progress() { return presentation.progress(); }

EMSCRIPTEN_KEEPALIVE void canvas_viewport(float aspect) {
    if (aspect <= 0.f) return;
    const float fitted = 2.f * std::atan(std::tan(field_of_view * .5f) * (16.f / 9.f) / aspect);
    fitted_fov = std::clamp(fitted, field_of_view, 85.f * PI / 180.f);
}
}
#endif

} // namespace canvas

World& dessendreWorld() {
    using namespace canvas;
    static World world = [] {
        World w;
        w.id = "dessendre-canvas";
        w.title = "Dessendre Canvas";
        w.zones = &studio;
        w.nZones = 1;
        w.grade.exposure = 1.21f;
        w.grade.fogIndoor = w.grade.fogOutdoor = {.006f,.01f,.02f};
        w.grade.fogIndoorK = w.grade.fogOutdoorK = .013f;
        w.grade.aoStrength = .65f;
        w.grade.bloom = .09f;
        w.grade.shafts = w.grade.kuwahara = w.grade.grain = 0.f;
        w.grade.reflections = false;
        w.init = [](const char* asset_root) { return prepare(dessendreWorld(), asset_root); };
        w.buildStatic = static_stage;
        w.buildDynamic = draw_exhibits;
        w.tick = [](float dt, Host& host) {
            presentation.advance(dt);
            if (accent_light < 0) return;
            auto& light = dessendreWorld().lights[accent_light];
            light.pos = presentation.light.at;
            light.col = presentation.light.color;
            host.setLightBase(accent_light, presentation.light.intensity);
        };
        w.camera = [](float) {
            Camera cam = presentation.camera;
            cam.fov = fitted_fov;
            return cam;
        };
        return w;
    }();
    return world;
}
