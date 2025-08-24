# tools_schema.py
TOOLS = [
  # ---- Delivery & Velocity / Trends ----
  {
    "type": "function",
    "function": {
      "name": "velocity_by_team_for_iteration",
      "description": "Velocity (completed story points) per team for a single iteration.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": {
            "type": "string",
            "description": "Natural name or path, e.g., 'Sprint 1' or 'Chatbot\\Release 1\\Sprint 1'"
          },
          "teams": { "type": "array", "items": { "type": "string" } }
        },
        "required": ["iteration"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "velocity_items_for_iteration",
      "description": "List all completed Issues/User Stories in an iteration with their story points (per-item breakdown, no team filter).",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": {
            "type": "string",
            "description": "Iteration name or full path, e.g., 'Sprint 1' or 'Chatbot\\Release 1\\Sprint 1'"
          }
        },
        "required": ["iteration"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "velocity_trend_by_team",
      "description": "Velocity trend (completed story points) across iterations; optional prefix/limit/team filters.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration_prefix": {
            "type": "string",
            "description": "Optional: Path prefix, e.g., 'Chatbot\\Release 1'. If omitted, include all sprints."
          },
          "last_n": {
            "type": "integer",
            "default": 0,
            "description": "Optional: limit to last N iterations; 0 = all."
          },
          "teams": {
            "type": "array",
            "items": { "type": "string" },
            "description": "Optional: case-insensitive substring(s) to match AreaPath, e.g., ['payments']"
          }
        }
      }
    }
  },

  # ---- Goals / Commit vs Delivered ----
  {
    "type": "function",
    "function": {
      "name": "commit_vs_completed_for_iteration",
      "description": "Compare committed SP vs completed SP for an iteration, grouped by team.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": { "type": "string", "description": "Natural name or path, e.g., 'Sprint 1'" },
          "teams": { "type": "array", "items": { "type": "string" } }
        },
        "required": ["iteration"]
      }
    }
  },

  # ---- Blockers & Risks ----
  {
    "type": "function",
    "function": {
      "name": "top_blockers_in_iteration",
      "description": "Items blocked or in blocker states within an iteration; optionally filter by team.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": { "type": "string" },
          "team": { "type": "string" }
        },
        "required": ["iteration"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "epics_with_unresolved_dependencies",
      "description": "Epics/Features with dependency-related tags that are not Done; filterable by area and/or iteration.",
      "parameters": {
        "type": "object",
        "properties": {
          "area_prefix": { "type": "string", "description": "Optional AreaPath prefix (UNDER ...)" },
          "iteration":   { "type": "string", "description": "Optional iteration name or path, e.g., 'Sprint 1' or 'Chatbot\\Release1\\Sprint 1'" }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "unresolved_dependencies",
      "description": "Find predecessor/successor pairs where the predecessor is not Done and the successor is still open. Optional filters by iteration and/or area.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration":   { "type": "string", "description": "Optional iteration scope, e.g., 'Sprint 1' (items in or impacting this sprint)" },
          "area_prefix": { "type": "string", "description": "Optional AreaPath filter" }
        }
      }
    }
  },

  # ---- Timeline & Forecasting ----
  {
    "type": "function",
    "function": {
      "name": "eta_for_feature",
      "description": "Very simple ETA for a Feature based on children story points done/remaining.",
      "parameters": {
        "type": "object",
        "properties": {
          "feature_id": { "type": "integer" },
          "iteration_velocity_hint": { "type": "number" }
        },
        "required": ["feature_id"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "forecast_feature_completion",
      "description": "Forecast completion for a Feature/Story by ID: target sprint/date + risk (on track / at risk / blocked).",
      "parameters": {
        "type": "object",
        "properties": {
          "feature_like": {
            "oneOf": [{"type": "integer"}, {"type": "string"}],
            "description": "Work item ID (int) or title-like string."
          }
        },
        "required": ["feature_like"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "forecast_feature_completion_by_title",
      "description": "Forecast completion for a Feature/Story by TITLE.",
      "parameters": {
        "type": "object",
        "properties": {
          "title": { "type": "string", "description": "Exact or partial title." }
        },
        "required": ["title"]
      }
    }
  },

  # ---- Resource & Team Insights ----
  {
    "type": "function",
    "function": {
      "name": "stories_per_developer_in_iteration",
      "description": "Count of stories currently assigned per developer in an iteration (simple load view).",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": { "type": "string" },
          "team": { "type": "string" }
        },
        "required": ["iteration"]
      }
    }
  },

  # ---- Scrum Masters: status and hygiene ----
  {
    "type": "function",
    "function": {
      "name": "stories_not_updated_since",
      "description": "Stories in iteration that haven't changed in N days (workflow hygiene).",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": { "type": "string" },
          "older_than_days": { "type": "integer", "default": 3 },
          "team": { "type": "string" }
        },
        "required": ["iteration"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "items_in_qa_or_code_review",
      "description": "Items currently in QA/Code Review (by state or tags) within iteration/team.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": { "type": "string" },
          "team": { "type": "string" }
        },
        "required": ["iteration"]
      }
    }
  },
  {
  "type": "function",
  "function": {
    "name": "assigned_work_items",
    "description": "List (and implicitly count) work items assigned to a person. If 'iteration' is omitted, return items across ALL iterations (project-wide). Includes Issues, Tasks, and Bugs by default.",
    "parameters": {
      "type": "object",
      "properties": {
        "iteration": {
          "type": "string",
          "description": "Optional iteration name or full path. Accepts 'current', 'this sprint', or '@current' to scope to the current sprint."
        },
        "assignee":  {
          "type": "string",
          "description": "Display name or email. Use 'me' to target the PAT user. If omitted, returns everyone’s items in the scope."
        },
        "include_types": {
          "type": "array",
          "items": { "type": "string" },
          "description": "Optional work item types to include, e.g., ['Issue','Task','Bug'] (default)."
        }
      },
      "required": []
    }
  }
},
  {
    "type": "function",
    "function": {
      "name": "assigned_stories",
      "description": "List (and implicitly count) user stories (Issues) assigned to a person. If 'iteration' is omitted, return items across ALL iterations (project-wide).",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": {
            "type": "string",
            "description": "Optional iteration name or full path. Accepts 'current', 'this sprint', or '@current' to scope to the current sprint."
          },
          "assignee":  {
            "type": "string",
            "description": "Display name or email. Use 'me' to target the PAT user. If omitted, returns everyone’s stories in the scope."
          }
        },
        "required": []
      }
    }
  },

  {
    "type": "function",
    "function": {
      "name": "carried_over_items",
      "description": "Items in current iteration whose CreatedDate is before the iteration start (carried in).",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": { "type": "string" },
          "team": { "type": "string" }
        },
        "required": ["iteration"]
      }
    }
  },

  # ---- Product Owners: backlog hygiene ----
  {
    "type": "function",
    "function": {
      "name": "stories_missing_acceptance_criteria",
      "description": "User stories missing acceptance criteria field under an area/iteration scope.",
      "parameters": {
        "type": "object",
        "properties": {
          "area_prefix": { "type": "string" },
          "iteration": { "type": "string" }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "stories_without_estimates",
      "description": "User stories with empty Story Points under a given scope.",
      "parameters": {
        "type": "object",
        "properties": {
          "area_prefix": { "type": "string" },
          "iteration": { "type": "string" }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "unassigned_high_priority_stories",
      "description": "High-priority stories (Priority = 1) that are unassigned to anyone; optional area/iteration filters.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": { "type": "string", "description": "Optional iteration name or path." },
          "area_prefix": { "type": "string", "description": "Optional AreaPath prefix." }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "high_priority_stories",
      "description": "List high-priority user stories (Priority = 1), optionally filtered by iteration, area, and/or assignee. Includes assigned and unassigned.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration":   { "type": "string", "description": "Optional iteration name or path, e.g., 'Sprint 2' or 'Chatbot\\Release 1\\Sprint 2'" },
          "area_prefix": { "type": "string", "description": "Optional AreaPath prefix to filter UNDER this area" },
          "assignee":    { "type": "string", "description": "Optional display name or email substring to match AssignedTo" }
        }
      }
    }
  },

  # ---- Convenience: human-friendly status by title ----
  {
    "type": "function",
    "function": {
      "name": "feature_or_epic_status_by_title",
      "description": "Get status for a Feature/Epic by TITLE (no numeric ID needed).",
      "parameters": {
        "type": "object",
        "properties": {
          "title": {
            "type": "string",
            "description": "Exact or partial title, e.g., 'Checkout revamp'"
          },
          "include_children": {
            "type": "boolean",
            "default": False,
            "description": "If true, include direct child stories/issues of the item."
          },
          "include_parents": {
            "type": "boolean",
            "default": False,
            "description": "If true, include parent epics/features of the item."
          }
        },
        "required": ["title"]
      }
    }
  },

  # ---- Between Sprints ----
  {
    "type": "function",
    "function": {
      "name": "carried_over_between_sprints",
      "description": "Items carried from Sprint A to Sprint B. Supports strict snapshot or loose history modes.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration_from": { "type": "string", "description": "e.g., 'Sprint 1' or full path" },
          "iteration_to":   { "type": "string", "description": "e.g., 'Sprint 2' or full path" },
          "team":           { "type": "string", "description": "Optional AreaPath filter" },
          "mode":           { "type": "string", "enum": ["auto","strict","loose"], "default": "auto" }
        },
        "required": ["iteration_from", "iteration_to"]
      }
    }
  },

  # ---- Generic / Activity ----
  {
    "type": "function",
    "function": {
      "name": "what_changed_since",
      "description": "List of items changed since a given date, optionally filtered by area/iteration.",
      "parameters": {
        "type": "object",
        "properties": {
          "since_yyyy_mm_dd": { "type": "string" },
          "area_prefix": { "type": "string" },
          "iteration": { "type": "string" }
        },
        "required": ["since_yyyy_mm_dd"]
      }
    }
  },

  # ---- Original demo tools kept ----
  {
    "type": "function",
    "function": {
      "name": "get_sprint_velocity_by_team",
      "description": "Velocity (completed story points) per team for a given iteration/sprint.",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration": { "type": "string" },
          "teams": { "type": "array", "items": { "type": "string" } }
        },
        "required": ["iteration"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "items_stuck_in_phase",
      "description": "Work items stuck in a given state for N+ days. Optionally filter by team/iteration.",
      "parameters": {
        "type": "object",
        "properties": {
          "state": { "type": "string" },
          "older_than_days": { "type": "integer", "default": 3, "minimum": 1 },
          "team": { "type": "string" },
          "iteration": { "type": "string" }
        },
        "required": ["state"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "recent_high_priority_bugs",
      "description": "List high-priority bugs opened in the last N days (Priority <= 2).",
      "parameters": {
        "type": "object",
        "properties": {
          "days": { "type": "integer", "default": 7, "minimum": 1 },
          "team": { "type": "string" }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "feature_or_epic_status",
      "description": "Status and simple completion forecast for a feature or epic, with optional children and/or parents.",
      "parameters": {
        "type": "object",
        "properties": {
          "work_item_id": { "type": "integer" },
          "include_children": {
            "type": "boolean",
            "default": False,
            "description": "If true, include child items (stories/issues)."
          },
          "include_parents": {
            "type": "boolean",
            "default": False,
            "description": "If true, include parent epics/features."
          }
        },
        "required": ["work_item_id"]
      }
    }
  },

  # =======================
  # NEW — Mission 1 General
  # =======================
  {
    "type": "function",
    "function": {
      "name": "list_projects",
      "description": "List all projects visible to the PAT.",
      "parameters": { "type": "object", "properties": {} }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "list_teams",
      "description": "List teams in the current project (or a given project).",
      "parameters": {
        "type": "object",
        "properties": {
          "project": { "type": "string", "description": "Optional explicit project name. Defaults to ADO_PROJECT env." }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "list_iterations",
      "description": "List all iteration paths (optionally under a prefix).",
      "parameters": {
        "type": "object",
        "properties": {
          "iteration_prefix": { "type": "string", "description": "Optional path prefix, e.g., 'Release 1' or 'Chatbot\\Release 1'." },
          "include_dates": { "type": "boolean", "default": True }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "list_areas",
      "description": "List all leaf Area paths (optionally under a prefix).",
      "parameters": {
        "type": "object",
        "properties": {
          "area_prefix": { "type": "string", "description": "Optional path prefix, e.g., 'Chatbot' or 'Chatbot\\Payments'." }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "count_work_items",
      "description": "Count work items with optional filters; if no team is specified, returns per-team grouping (Mission 2).",
      "parameters": {
        "type": "object",
        "properties": {
          "work_item_type": { "type": "string", "description": "Optional: 'Issue', 'Task', 'Bug', 'Feature', 'Epic'." },
          "state": { "type": "string", "description": "Optional state filter (e.g., 'Done', 'Doing', 'To Do'). If omitted, defaults to open-only unless include_closed=true." },
          "iteration": { "type": "string", "description": "Optional iteration name or path." },
          "area_prefix": { "type": "string", "description": "Optional AreaPath filter (UNDER)." },
          "team": { "type": "string", "description": "Optional explicit team AreaPath. If omitted: group by team." },
          "include_closed": { "type": "boolean", "description": "If true and no explicit state is given, include Done/Closed/Resolved in the count. Default false." }
        }
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "list_work_items",
      "description": "List work items with smart defaults (project-wide snapshot) or with optional filters, including description-based filters.",
      "parameters": {
        "type": "object",
        "properties": {
          "team": { "type": "string", "description": "AreaPath prefix or team path to filter UNDER (team name also accepted)." },
          "iteration": { "type": "string", "description": "Iteration name or full IterationPath (e.g., 'Sprint 3' or 'Project\\Release 1\\Sprint 3')." },
          "work_item_type": { "type": "string", "description": "Work item type (e.g., 'Bug', 'Task', 'Issue', 'User Story')." },
          "state": { "type": "string", "description": "ONLY return this state. Accepts friendly synonyms: 'Done' (~ Done/Closed/Resolved), 'Doing' (~ In Progress/Doing), 'To Do' (~ To Do/New)." },
          "limit": { "type": "integer", "description": "Max items to return (default 50)." },
          "include_closed": { "type": "boolean", "description": "If true (and no explicit state), include Done/Closed/Resolved. Default false." },
          "has_description": { "type": "boolean", "description": "Only return items with a non-empty System.Description." },
          "missing_description": { "type": "boolean", "description": "Only return items where System.Description is empty." },
          "description_contains": { "type": "string", "description": "Case-insensitive substring to match in System.Description (server- or client-side filtered)." },
          "snippet_chars": { "type": "integer", "default": 140, "description": "If description filtering is used, return a snippet of this many chars." }
        },
        "required": []
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "work_item_description_by_title",
      "description": "Return only the plain-text description for a work item resolved by TITLE.",
      "parameters": {
        "type": "object",
        "properties": {
          "title": { "type": "string" },
          "preferred_types": {
            "type": "array",
            "items": { "type": "string" },
            "description": "Optional type preference order, e.g., ['Feature','Epic','Issue']"
          },
          "max_chars": {
            "type": "integer",
            "description": "Max characters for the description (ellipsized). Default 600."
          }
        },
        "required": ["title"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "work_item_description_by_id",
      "description": "Return only the plain-text description for a work item by numeric ID.",
      "parameters": {
        "type": "object",
        "properties": {
          "id": { "type": "integer" },
          "max_chars": {
            "type": "integer",
            "description": "Ellipsize to this many characters. Default 600."
          }
        },
        "required": ["id"]
      }
    }
  },
  {
    "type": "function",
    "function": {
      "name": "find_items_by_description",
      "description": "Search items whose Description contains a given text; optional filters.",
      "parameters": {
        "type": "object",
        "properties": {
          "text": { "type": "string", "description": "Substring or words to look for (case-insensitive)." },
          "team": { "type": "string" },
          "iteration": { "type": "string" },
          "work_item_type": { "type": "string" },
          "limit": { "type": "integer", "default": 50 }
        },
        "required": ["text"]
      }
    }
  },

  {
    "type": "function",
    "function": {
      "name": "wiql_query",
      "description": "Run an ad-hoc WIQL and return selected fields (safe, non-hardcoded).",
      "parameters": {
        "type": "object",
        "properties": {
          "wiql": { "type": "string", "description": "Full WIQL SELECT ... FROM WorkItems WHERE ..." },
          "fields": { "type": "array", "items": { "type": "string" }, "description": "Optional fields to return; defaults to a safe set." }
        },
        "required": ["wiql"]
      }
    }
  },
]
