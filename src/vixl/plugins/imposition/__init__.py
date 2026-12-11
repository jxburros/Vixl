"""Print imposition: data merge into n-up sheets, and saddle-stitch booklets from multi-page documents."""

PLUGIN = {
    "name": "imposition",
    "title": "Print imposition",
    "summary": "Merge CSV rows into a template and impose the copies n-up on press sheets with marks and bleed; impose a "
               "multi-page document as a saddle-stitched booklet.",
    "kind": "workflows",
    "modules": ["imposition", "booklet", "workflow"],
    "workflows": ["workflow"],
}
