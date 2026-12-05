# FTT ModTool preview.101 — World Builder patrol routes

In World Builder, turn on **Show NPCs & enemies**. In Select mode click a placed project NPC or hostile NPC, then choose **Patrol route…**. The NPCs drawer also lets you select the actor by name.

Click at least two positions in the scene. Numbers show the order of travel and the last stop links back to the first. Select a numbered stop to delete it, or choose **Move stop** and click its new position. **Clear route** empties the draft. **Save route** commits it to the project as one undoable change. Cancel discards the draft. Save before switching actors or locations.

Routes stay in the actor’s current location. Outdoor project stops follow terrain height. Project interiors use the editor’s Z plane. Included original areas use the surface or plane picker. The project layer includes placed project NPCs of any allegiance. Original game populations and creature spawn lists are outside this layer.

Full-project export writes a native repeatable Patrol AI package and a closed chain of persistent XMarkerHeading references. Recruited companion packages keep priority. Timed/conditional NPC routines above the first all-day fallback keep their priority. Remove a patrol by clearing its stops and saving before moving the NPC to another location. Place stops on connected walkable terrain and test the loop in NVForever.
