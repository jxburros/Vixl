"""Printer's templates: read a template's coloured lines into role guides, reuse them as guide sets, and draw
simple packaging nets as dielines."""

PLUGIN = {
    "name": "print_templates",
    "title": "Print templates",
    "summary": "Import a printer's template (PNG or PSD) as role guides (safe areas, keep-outs, folds, trim) and "
               "save them as reusable guide sets; draw a folded card, sleeve or tuck-end box net as cut and fold "
               "dielines.",
    "kind": "workflows",
    "modules": ["detect", "psd_guides", "guide_sets", "nets", "workflow", "commands"],
    "operations": ["guide_sets", "nets"],
    "commands": ["guide_sets", "nets"],
    "workflows": ["workflow"],
    "hooks": {"resource-kind": ["guide_sets:resource_kind"], "cli-command": ["commands:command"]},
}
