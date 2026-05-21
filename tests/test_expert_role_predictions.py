from ground_ai import career


def test_expert_predictions_without_linkup_key_is_explicit(monkeypatch):
    monkeypatch.delenv("LINKUP_API_KEY", raising=False)
    monkeypatch.setattr(career, "load_dotenv", lambda *_args, **_kwargs: None)

    result = career.build_expert_role_predictions(
        "AI UX Engineer",
        {"role_key": "ai_ux_engineer", "title": "AI UX Engineer"},
        "Conversation designer",
        ["conversation design", "ux writing"],
    )

    assert result["status"] == "not_configured"
    assert result["setup_hint"]
    assert result["predictions"][0]["role_effect"] == "Low-fidelity design/prototype work gets cheaper"
    assert "Live expert-source search" in result["missing_source_classes"]


def test_expert_predictions_attach_linkup_evidence(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "results": [
                    {
                        "name": "AI Index Report",
                        "url": "https://aiindex.stanford.edu/report/",
                        "content": "AI is changing software skills, evaluation, productivity, and workflow design.",
                    },
                    {
                        "name": "Work Trend Index",
                        "url": "https://worklab.microsoft.com/report",
                        "content": "Employees are using AI to speed up work, but judgment and quality checks matter.",
                    },
                ]
            }

    monkeypatch.setenv("LINKUP_API_KEY", "test-key")
    monkeypatch.setattr(career, "load_dotenv", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(career.requests, "post", lambda *_args, **_kwargs: FakeResponse())

    result = career.build_expert_role_predictions(
        "AI Application Developer",
        {"role_key": "ai_application_developer", "title": "AI Application Developer"},
        "Conversation designer",
        ["conversation design", "python"],
    )

    assert result["status"] == "sourced"
    assert "academic AI research" in result["source_classes"]
    assert "workplace research" in result["source_classes"]
    assert result["predictions"][0]["source_backing"] == "source-backed"
    assert result["predictions"][0]["evidence"][0]["title"] in {"AI Index Report", "Work Trend Index"}


def test_visual_layers_distinguish_final_goal_from_wedge():
    role = {
        "role_key": "ai_ux_engineer",
        "title": "AI UX Engineer",
        "proof_projects": ["AI product prototype with measurable failure states"],
    }
    expert = {"status": "sourced", "sources": [{"title": "Source"}]}
    job_market = {"status": "not_populated"}

    visual = career.build_role_impact_visual(
        role,
        ["conversation design", "ux writing", "prompt design"],
        ["typescript", "react"],
        expert,
        job_market,
    )
    route = career.build_final_goal_route(
        "Conversation designer",
        "Software Developer",
        role,
        ["conversation design"],
        ["typescript"],
        expert,
    )

    assert visual["wedge"] == "Conversation design + interaction systems + prototype engineering + evals"
    assert visual["task_impacts"][0]["automation"] > visual["task_impacts"][0]["future_demand"]
    assert route["final_goal"] == "Software Developer"
    assert route["nearest_wedge"] == "AI UX Engineer"
    assert route["stages"][-1]["target"] == "Software Developer"


def test_unknown_target_does_not_force_seeded_ai_role():
    role = career.match_target_role("farmer")

    assert role["role_key"] == "custom_goal"
    assert role["match_confidence"] == "custom"
    assert role["title"] == "Evidence sprint"
