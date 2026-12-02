"""Verified authored-material contract, not a speculative engine roadmap."""
CAPABILITIES=(
    ('Object surfaces','Supported','Base color replacement, AO, roughness, metallic and DirectX normals.'),
    ('Height / parallax','Supported','Objects and terrain height-only sets. Terrain needs parallax on and anti-tiling off. Relief is not geometry.'),
    ('Reflection controls','Supported','Metallic requires authored reflections. Roughness scale, reflectance, metal gain and parallax depth are exported.'),
    ('Terrain ORM / normals','Not supported','Landscape currently uses only the height member.'),
    ('Skin, hair, FaceGen','Not supported','Authored PBR v1 excludes these surfaces, distant LOD, effects and UI.'),
    ('Subsurface / transmission','Unverified','No authored SSS or transmission contract confirmed. Glass study is preview only.'),
    ('Separate PBR albedo','Reserved','Use ordinary diffuse replacement; the reserved _albedo member is not read in v1.'),
)
