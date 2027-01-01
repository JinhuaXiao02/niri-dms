// Ghostty cursor trail. Preserve the original frame, especially glyphs and alpha.
void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    fragColor = texture(iChannel0, fragCoord / iResolution.xy);
    float age = iTime - iTimeCursorChange;
    if (age < 0.0 || age >= 0.26 || iFocus == 0 || iTime - iTimeFocus < 0.20) return;
    vec2 start = iPreviousCursor.xy + iPreviousCursor.zw * vec2(0.5, -0.5);
    vec2 end = iCurrentCursor.xy + iCurrentCursor.zw * vec2(0.5, -0.5);
    vec2 delta = end - start;
    float dist = length(delta);
    float cell = iCurrentCursor.w;
    if (cell < 1.0) return;
    // A new prompt has its cursor directly below a colored status row.
    if (end.x < 4.4*cell && abs(delta.y) > 0.8*cell &&
        fragCoord.y > iCurrentCursor.y && fragCoord.y < iCurrentCursor.y + cell) {
        float x = fragCoord.x / cell;
        float light = 1.0 - smoothstep(0.0, 2.5, abs(x - (age*90.0 - 2.0)));
        float value = max(fragColor.r, max(fragColor.g, fragColor.b));
        float weight = smoothstep(0.13, 0.21, value) * (1.0 - smoothstep(0.42, 0.65, value));
        fragColor.rgb = mix(fragColor.rgb, iCurrentCursorColor.rgb*fragColor.a, light*weight*0.31);
        return;
    }
    if (age >= 0.17 || dist < cell * 0.85 || dist > cell * 27.0) return;
    float t = age / 0.17;
    float along = dot(fragCoord - start, delta) / (dist * dist);
    float tail = max(1.0 - 9.0 * cell / dist, 1.0 - pow(1.0 - t, 3.0));
    if (along <= tail || along >= 1.0) return;
    float u = (along - tail) / (1.0 - tail);
    float width = mix(0.5, cell * 0.21, u * u);
    float d = length(fragCoord - start - along * delta);
    float glow = (1.0 - smoothstep(0.0, width + 0.9, d)) * u * (1.0 - t);
    float mask = 1.0 - smoothstep(0.18, 0.60, max(fragColor.r, max(fragColor.g, fragColor.b)));
    fragColor.rgb = mix(fragColor.rgb, iCurrentCursorColor.rgb * fragColor.a, 0.68 * glow * mask);
}
