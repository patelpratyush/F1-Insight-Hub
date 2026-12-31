/**
 * The paint is drawn from the surface's position on the car, not from a texture: every edge stays sharp
 * at any zoom, one geometry serves every team, and a livery is a handful of uniforms.
 * Axes are the model's: x forward, y up, z to the car's right, metres.
 */
export const PATTERN_INDEX = { keel: 0, spear: 1, split: 2, sweep: 3, band: 4 } as const;

export const LIVERY_UNIFORMS = /* glsl */ `
  uniform vec3 uPrimary;
  uniform vec3 uSecondary;
  uniform vec3 uAccent;
  uniform vec3 uInk;
  uniform float uPattern;
  uniform sampler2D uDecal;
  vec2 decalAt(vec2 uv) { return uv; }
`;

export const LIVERY_FUNCTIONS = /* glsl */ `
  // 1 where value is below edge, softened over one pixel.
  float under(float value, float edge) {
    float d = edge - value;
    return clamp(d / max(fwidth(d), 1e-5) + 0.5, 0.0, 1.0);
  }
  float over(float value, float edge) { return 1.0 - under(value, edge); }
  float seg(float x, float x0, float y0, float x1, float y1) { return mix(y0, y1, clamp((x - x0) / (x1 - x0), 0.0, 1.0)); }
  // The keel line: one crease from the nose tip to the gearbox. Bodywork below it is bare carbon.
  float keelLine(float x) {
    if (x > 1.4) return x > 2.2 ? seg(x, 2.2, 0.300, 2.8, 0.235) : seg(x, 1.4, 0.395, 2.2, 0.300);
    if (x > 0.35) return x > 0.75 ? seg(x, 0.75, 0.440, 1.4, 0.395) : seg(x, 0.35, 0.455, 0.75, 0.440);
    if (x > -0.6) return x > 0.0 ? seg(x, 0.0, 0.425, 0.35, 0.455) : seg(x, -0.6, 0.440, 0.0, 0.425);
    return x > -1.3 ? seg(x, -1.3, 0.475, -0.6, 0.440) : seg(x, -2.4, 0.520, -1.3, 0.475);
  }
  // The scheme's ink, unless the panel under it is nearly as light or dark: numbers cross pattern edges.
  vec3 inkOn(vec3 under) {
    const vec3 weights = vec3(0.2126, 0.7152, 0.0722);
    float a = dot(under, weights) + 0.05;
    float b = dot(uInk, weights) + 0.05;
    return max(a, b) / min(a, b) > 2.5 ? uInk : (a > 0.23 ? vec3(0.008) : vec3(0.93));
  }

  float decal(vec2 uv, float row) {
    if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) return 0.0;
    return texture2D(uDecal, decalAt(vec2(uv.x, (uv.y + row) * 0.5))).r;
  }
  // rgb: colour, a: how much bare carbon shows.
  vec4 livery(vec3 p, vec3 n) {
    float X = p.x, Z = p.y, side = abs(p.z);
    float flank = sign(p.z); // +1 on the car's right
    vec3 colour = uPrimary;
    float carbon = 0.0;
    bool frontWing = (X > 1.93 && (side > 0.155 || Z < 0.235)) || (X > 1.7 && side > 0.4);
    bool rearWing = X < -2.40 && Z > 0.44;

    if (frontWing) {
      carbon = 1.0;
      if (side > 0.93) {
        colour = mix(uPrimary, uAccent, under(Z, 0.150));
        carbon = 0.0;
      } else {
        float flap = over(Z, 0.205 + (X - 1.95) * -0.10) * over(side, 0.30);
        colour = uPrimary;
        carbon = 1.0 - flap;
      }
    } else if (rearWing) {
      carbon = 1.0;
      if (side > 0.6405 && Z > 0.80) {
        colour = mix(uPrimary, uAccent, under(Z, 0.822));
        carbon = 0.0;
      } else if (X < -2.645 && Z > 0.958 + (-2.662 - X) * 0.35) {
        colour = uPattern > 1.5 && uPattern < 2.5 ? uAccent : uPrimary;
        carbon = 0.0;
      }
    } else {
      float line = keelLine(X);
      if (uPattern < 0.5) { // keel: a pinstripe over the carbon and a coloured tail
        colour = mix(colour, uSecondary, under(X + 0.55 * (Z - 0.6), -1.30));
        colour = mix(colour, uAccent, under(abs(X + 0.55 * (Z - 0.6) + 1.30), 0.018));
      } else if (uPattern < 1.5) { // spear: a wedge that opens along the flank towards the tail
        float mid = 0.60 + (X + 0.3) * 0.02;
        float half_ = clamp((0.95 - X) * 0.085, 0.0, 0.17);
        float w = under(abs(Z - mid), half_) * under(X, 0.95);
        colour = mix(colour, uAccent, under(abs(Z - mid), half_ + 0.016) * under(X, 0.95));
        colour = mix(colour, uSecondary, w);
        colour = mix(colour, uSecondary, over(X, 2.18) * under(side, 0.3));
      } else if (uPattern < 2.5) { // split: a dark tail behind a raked line
        float cut = X + 0.9 * (Z - 0.55);
        colour = mix(colour, uAccent, under(cut, -0.28));
        colour = mix(colour, uSecondary, under(cut, -0.335));
      } else if (uPattern < 3.5) { // sweep: two raked ribbons over the engine cover
        float r = X + 1.25 * (Z - 0.6);
        colour = mix(colour, uSecondary, under(r, -1.12));
        colour = mix(colour, uAccent, under(abs(r + 0.86), 0.075));
        colour = mix(colour, uAccent, under(abs(Z - line - 0.045), 0.012) * under(X, 1.9));
      } else { // band: a stripe down the spine, pale engine cover
        colour = mix(colour, uSecondary, under(abs(X + 0.7 * (Z - 0.7) + 1.42), 0.16));
        colour = mix(colour, uAccent, under(abs(X + 0.7 * (Z - 0.7) + 1.42), 0.014) * 0.0);
        colour = mix(colour, uAccent, under(abs(X + 0.7 * (Z - 0.7) + 1.235), 0.014));
      }
      colour = mix(colour, uAccent, under(Z, line + 0.016));
      carbon = under(Z, line);
      carbon = max(carbon, under(X + 0.55 * (Z - 0.6), -1.90)); // the gearbox stays bare
      // Halo, cockpit rim, airbox and sidepod throats.
      if ((X > 0.02 && X < 0.75 && Z > 0.742 && side < 0.32) || (X > -0.42 && X <= 0.02 && Z > 0.868)) {
        if (!(X > 0.27 && X < 0.40 && side > 0.435)) carbon = 1.0;
      }
      if (X > -0.92 && X < -0.475 && Z > 0.92 && side < 0.075 && n.z * p.z + n.y * (Z - 1.0) < 0.0) carbon = 1.0;
      if (X > -0.35 && X < 0.12 && Z > 0.38 && Z < 0.70 && side > 0.27 && side < 0.70
          && n.z * (p.z - flank * 0.49) + n.y * (Z - 0.55) < 0.0) carbon = 1.0;
      if (X > 0.27 && X < 0.40 && side > 0.435 && Z > 0.757) { colour = uAccent; carbon = 0.0; } // mirrors

      // Number on the engine cover and nose, driver code on the sidepod. Each reads from outside the car.
      float facing = abs(n.z);
      if (facing > 0.2 && X < -0.7 && side < 0.4) {
        vec2 uv = vec2(flank * (X + 1.10) / 0.40, (Z - 0.905) / 0.20) + 0.5;
        colour = mix(colour, inkOn(colour), decal(uv, 1.0) * (1.0 - carbon));
      }
      if (facing > 0.2 && side > 0.40) {
        vec2 uv = vec2(flank * (X + 0.60) / 0.28, (Z - 0.575) / 0.14) + 0.5;
        colour = mix(colour, inkOn(colour), decal(uv, 0.0) * (1.0 - carbon));
      }
      if (n.y > 0.3 && X > 1.62 && X < 2.2) {
        vec2 uv = vec2(-p.z / 0.26, -(X - 1.90) / 0.27) + 0.5;
        colour = mix(colour, inkOn(colour), decal(uv, 1.0) * (1.0 - carbon));
      }
    }
    return vec4(colour, carbon);
  }
`;
