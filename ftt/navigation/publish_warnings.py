"""One actionable navigation summary after a successful publish."""

def summary(report):
    groups=[]
    for key,title in (("navigation_door_warnings","Project navigation and door landings"),("original_navigation_warnings","Original-game arrivals"),("map_marker_warnings","Fast travel destinations")):
        rows=list(dict.fromkeys(report.get(key,())))
        if rows:
            groups.append(title+":\n"+"\n".join(rows[:6])+(f"\n… {len(rows)-6} more in the export report." if len(rows)>6 else ""))
    if not groups:return ""
    return "The mod was published successfully. Navigation still needs review before relying on NPC traversal.\n\n"+"\n\n".join(groups)+"\n\nWorld Builder → Navigation → Inspect door landings. Adjust travel arrivals or regenerate missing project meshes. Original-game meshes are not modified. Full details remain in the export report."
