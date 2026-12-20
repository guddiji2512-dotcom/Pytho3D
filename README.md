# Pytho3D Studio — Android Landscape Prototype

## Included
- Landscape-only Kivy application
- Python script editor and Run Script
- Python command terminal and Run Command
- OpenGL ES 3D viewport with touch orbit and zoom
- Cube and plane scene objects
- Object selection list
- Timeline frame slider and Play/Pause
- Linear keyframe position interpolation
- OBJ + MTL export and GLB 2.0 export

## Important prototype limits
- Lighting is currently basic vertex-color rendering; physically based lighting and image textures are not implemented yet.
- Object selection is through the object selector, not viewport picking.
- Keyframe playback currently animates object location only. Rotation/scale animation and GLB animation export are not yet implemented.
- Android rendering/build has not yet been verified on a physical device.

## Build
GitHub Actions → Build Pytho3D Android APK → Run workflow.
