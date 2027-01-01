#language slang 2026
import kitty_custom_shader_types;
public float4 fragment_main(float4 color, KittyTextures textures, KittyCustomShaderData d) {
    if (d.active_window_alternate_screen > 0.5 || d.active_window_command_running > 0.5)
        return color;
    float4 box = d.cursor_trail_history_to[0];
    float height = box.z - box.w;
    float x = textures.pos.x - d.active_window_geometry.x;
    if (height <= 0 || x < 0 || x >= d.active_window_geometry.z ||
        textures.pos.y < box.z || textures.pos.y >= box.z + height || textures.pos.y >= d.active_window_geometry.y + d.active_window_geometry.w)
        return color;
    float u = x * float(d.viewport_size_pixels.x) / (height * float(d.viewport_size_pixels.y));
    float t = textures.animation_progress;
    float light = 1.0 - smoothstep(0.0, 2.5, abs(u - (t*23.0-3.0)));
    float value = max(color.r, max(color.g, color.b));
    float weight = smoothstep(0.022, 0.06, value) * (1.0 - smoothstep(0.38, 0.84, value));
    return float4(lerp(color.rgb, d.cursor_color.rgb * color.a, light * weight * 0.34),color.a);
}
