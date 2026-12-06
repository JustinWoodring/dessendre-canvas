#include "presentation.h"
#ifdef __EMSCRIPTEN__
#include <emscripten.h>
#endif

namespace canvas {
#include "deck_data.h"

namespace {
Presentation presentation(slides);
struct Piece { MeshBuilder mesh; int original = 0, highlighted = 0; };
std::array<Piece, part_count> pieces;
int selected = -1, floor_mat = 0, grid_mat = 0;
Zone studio{{-12.f,-.3f,-12.f},{12.f,5.2f,12.f},"Canvas","canvas",1.35f};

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

bool prepare(World& world) {
    floor_mat = material("studio floor", {.032f,.046f,.065f}, .92f, 0.f, .04f);
    grid_mat = material("studio grid", {.057f,.084f,.12f}, .9f, 0.f, .1f, floor_mat);
    for (std::size_t i = 0; i < part_count; ++i) {
        const auto& part = parts[i];
        auto& piece = pieces[i];
        piece.original = material("exhibit finish", part.color, .42f, .08f, .12f, floor_mat);
        piece.highlighted = material("selected exhibit", lerp(part.color, {1.f,.88f,.55f}, .24f), .35f, .05f, .55f, floor_mat);
        const auto half = part.size * .5f;
        switch (part.shape) {
            case Shape::box: piece.mesh.box(-half, half, piece.original); break;
            case Shape::sphere: piece.mesh.ellipsoid({}, half, 10, 20, piece.original); break;
            case Shape::cylinder: piece.mesh.cyl({0.f,-half.y,0.f}, half.x, part.size.y, 28, piece.original); break;
        }
    }
    (void)dessendre::add_light(world, {.col={.97f,.89f,.77f},.intensity=3.0f,.dynamic=true,.shadow=0,
        .directional=true,.dir=norm(V3{-3.f,6.f,4.f}),.name="warm key"});
    (void)dessendre::add_light(world, {.col={.41f,.66f,1.f},.intensity=1.6f,.dynamic=true,
        .directional=true,.dir=norm(V3{5.f,3.f,-3.f}),.name="cool rim"});
    return true;
}

void static_stage(MeshBuilder& mesh) {
    constexpr float limit = 105.f;
    mesh.box({-limit,-.18f,-limit},{limit,0.f,limit},floor_mat);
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

void draw_exhibits(MeshBuilder& mesh, float, float, const DynState&, DynRanges& range) {
    std::size_t count = 0;
    for (const auto& piece : pieces) count += piece.mesh.v.size();
    mesh.reserve(count);
    for (std::size_t i = 0; i < part_count; ++i) {
        const V3 offset = parts[i].at + presentation.offsets[i];
        const auto& piece = pieces[i];
        const float material_id = (float)(selected == (int)i ? piece.highlighted : piece.original);
        for (const auto& v : piece.mesh.v)
            mesh.v.push_back({v.px+offset.x,v.py+offset.y,v.pz+offset.z,v.nx,v.ny,v.nz,v.u,v.v,material_id});
    }
    range.cast = range.cards = range.blend = (int)mesh.v.size();
}
}

#ifdef __EMSCRIPTEN__
extern "C" {
EMSCRIPTEN_KEEPALIVE void canvas_goto(int next, int instant) {
    if (next < 0 || next >= (int)slide_count) return;
    if ((std::size_t)next != presentation.index()) selected = -1;
    presentation.go((std::size_t)next, instant != 0);
}

EMSCRIPTEN_KEEPALIVE void canvas_select(int part) {
    selected = part >= 0 && part < (int)part_count && slides[presentation.index()].inspectable[part] ? part : -1;
}

EMSCRIPTEN_KEEPALIVE int canvas_pick(float x, float y, float aspect) {
    const Camera& camera = presentation.camera;
    const V3 front = norm(camera.at - camera.pos);
    const V3 right = norm(cross(front, V3{0,1,0}));
    const V3 up = cross(right, front);
    const float f = std::tan(camera.fov * .5f);
    const V3 ray = front + right * (x * f * aspect) + up * (y * f);
    int best = -1;
    float nearest = miss;
    for (std::size_t i = 0; i < part_count; ++i) {
        const auto& part = parts[i];
        const float t = hit(part.shape, camera.pos - (part.at + presentation.offsets[i]), ray, part.size * .5f);
        if (t < nearest) { nearest = t; best = (int)i; }
    }
    return best >= 0 && slides[presentation.index()].inspectable[best] ? best : -1;
}

EMSCRIPTEN_KEEPALIVE float canvas_progress() { return presentation.progress(); }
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
        w.init = [](const char*) { return prepare(dessendreWorld()); };
        w.buildStatic = static_stage;
        w.buildDynamic = draw_exhibits;
        w.presentationCamera = [](float dt) { return presentation.advance(dt); };
        return w;
    }();
    return world;
}
