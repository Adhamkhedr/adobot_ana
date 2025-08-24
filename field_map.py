# field_map.py  — SAFE (built-ins only)

# ===== EPIC =====
EPIC_ATTR = {
    "EPIC ID / Link":   "System.Id",
    "EPIC Name":        "System.Title",
    "Description":      "System.Description",
    "Area":             "System.AreaPath",
    "Iteration":        "System.IterationPath",
    "Tag":              "System.Tags",
    "Priority":         "Microsoft.VSTS.Common.Priority",
    "State":            "System.State",
    "Reason":           "System.Reason",
    "Assigned To":      "System.AssignedTo",
    "Created By":       "System.CreatedBy",
    "Creation date":    "System.CreatedDate",
    # Add customs only if they exist in your org:
    # "Planned Start":  "Custom.PlannedStart",
    # "Target date":    "Microsoft.VSTS.Scheduling.TargetDate",
    # "Risk":           "Custom.Risk",
    # "PPM_ID":         "Custom.PPM_ID",
}

# ===== FEATURE =====
FEATURE_ATTR = {
    "Feature ID / Link": "System.Id",
    "Feature Name":      "System.Title",
    "Description":       "System.Description",
    "Area":              "System.AreaPath",
    "Iteration":         "System.IterationPath",
    "Tag":               "System.Tags",
    "State":             "System.State",
    "Reason":            "System.Reason",
    "Priority":          "Microsoft.VSTS.Common.Priority",
    "Assigned To":       "System.AssignedTo",
    "Created By":        "System.CreatedBy",
    "Creation date":     "System.CreatedDate",
    # Built-in effort field sometimes used on Features:
    "Effort":            "Microsoft.VSTS.Scheduling.Effort",
    # If your Feature truly has Story Points and you know the refname, add it:
    # "Story Points":    "Custom.StoryPoints",  # <-- replace with your actual refname if confirmed
}

# ===== USER STORY / ISSUE =====
USER_STORY_ATTR = {
    "User story ID / Link": "System.Id",
    "User Story Name":      "System.Title",
    "Description":          "System.Description",                      # <-- built-in; helpful for desc-only asks
    "Story Points":         "Microsoft.VSTS.Scheduling.StoryPoints",
    "Priority":             "Microsoft.VSTS.Common.Priority",
    "State":                "System.State",
    "Reason":               "System.Reason",
    "Iteration":            "System.IterationPath",
    "Area":                 "System.AreaPath",
    "Assigned To":          "System.AssignedTo",
    "Created By":           "System.CreatedBy",
    "Creation date":        "System.CreatedDate",
    "Tag":                  "System.Tags",
    # Optional customs (only add when real in your org):
    # "Acceptance criteria": "Custom.AcceptanceCriteria",
    # "Planned Start":       "Custom.PlannedStart",
    # "Planned End Date":    "Custom.PlannedEndDate",
    # "Definition of done":  "Custom.DefinitionOfDone",
}

# ===== TASK =====
TASK_ATTR = {
    "Task ID / Link":     "System.Id",
    "Task Name":          "System.Title",
    "Description":        "System.Description",                        # <-- built-in; optional but safe
    "Original Estimate":  "Microsoft.VSTS.Scheduling.OriginalEstimate",
    "Remaining":          "Microsoft.VSTS.Scheduling.RemainingWork",
    "Completed":          "Microsoft.VSTS.Scheduling.CompletedWork",
    "State":              "System.State",
    "Reason":             "System.Reason",
    "Priority":           "Microsoft.VSTS.Common.Priority",
    "Activity":           "Microsoft.VSTS.Common.Activity",
    "Iteration":          "System.IterationPath",
    "Area":               "System.AreaPath",
    "Assigned To":        "System.AssignedTo",
    "Created By":         "System.CreatedBy",
    "Creation date":      "System.CreatedDate",
    "Tag":                "System.Tags",
    # "System Name":      "Custom.SystemName",   # add only if real
    # "Impacted team":    "Custom.ImpactedTeam", # add only if real
    # "Planned Start":    "Custom.PlannedStart",
    # "Planned End Date": "Custom.PlannedEndDate",
}

# ===== BUG =====
BUG_ATTR = {
    "ID":          "System.Id",
    "Title":       "System.Title",
    "Description": "System.Description",                              # <-- built-in; optional but safe
    "State":       "System.State",
    "Created":     "System.CreatedDate",
    "Priority":    "Microsoft.VSTS.Common.Priority",
    "Assignee":    "System.AssignedTo",
    "Iteration":   "System.IterationPath",
    "Area":        "System.AreaPath",
}

def labels_for(wi_type: str):
    # Treat both "User Story" and "Issue" the same for labels/formatting
    if wi_type in ("User Story", "Issue"): return USER_STORY_ATTR
    if wi_type == "Epic": return EPIC_ATTR
    if wi_type == "Feature": return FEATURE_ATTR
    if wi_type == "Task": return TASK_ATTR
    if wi_type == "Bug": return BUG_ATTR
    return {}

def fields_for(wi_type: str):
    """Return just the refnames (drop Nones)."""
    return [ref for ref in labels_for(wi_type).values() if ref]

# Handlers import this to request fields:
FIELD_MAP = {
    "Epic":       fields_for("Epic"),
    "Feature":    fields_for("Feature"),
    "User Story": fields_for("User Story"),
    "Issue":      fields_for("User Story"),  # alias to the same field list
    "Task":       fields_for("Task"),
    "Bug":        fields_for("Bug"),
}
