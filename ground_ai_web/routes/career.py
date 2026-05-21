import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from ground_ai.career import (
    build_career_path_brief,
    build_expert_role_predictions,
    build_final_goal_route,
    build_role_impact_visual,
    bootstrap_default_career,
    extract_text_from_cv,
    generate_transition_plan,
    get_ai_path_context,
    get_career_path_brief,
    get_career_impact_claims,
    get_latest_career_path_brief,
    get_latest_plan,
    load_job_pipeline_market_snapshot,
    mark_job_market_for_custom_goal,
    match_target_role,
    get_or_create_default_profile,
    recommend_target_roles,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))


def _decode_profile(profile: dict) -> dict:
    profile = dict(profile)
    for key, default in [
        ("constraints_json", {}),
        ("skills_json", []),
        ("preferences_json", {}),
    ]:
        try:
            profile[key.replace("_json", "")] = json.loads(profile.get(key) or "null") or default
        except json.JSONDecodeError:
            profile[key.replace("_json", "")] = default
    return profile


@router.get("/career", response_class=HTMLResponse)
async def career_home(request: Request):
    data = bootstrap_default_career()
    profile = _decode_profile(data["profile"])
    target_role_key = ""
    if data["plan"]:
        target_role_key = data["plan"].get("target_role_key") or ""
    elif data["recommendations"]:
        target_role_key = data["recommendations"][0].get("role_key") or ""
    return templates.TemplateResponse(request, "career.html", context={
        "profile": profile,
        "recommendations": data["recommendations"],
        "plan": data["plan"],
        "latest_brief": get_latest_career_path_brief(data["profile"]["id"]),
        "path_context": get_ai_path_context(target_role_key),
        "impact_claims": get_career_impact_claims(target_role_key),
    })


@router.post("/career/briefs/generate")
async def career_brief_generate(
    request: Request,
    target_title: str = Form(...),
    current_role: str = Form(default=""),
    pasted_profile: str = Form(default=""),
    cv_file: UploadFile | None = File(default=None),
):
    text_parts = []
    source_filename = ""
    if current_role.strip():
        text_parts.append(f"Current role: {current_role.strip()}")
    if pasted_profile.strip():
        text_parts.append(pasted_profile.strip())

    parse_warning = ""
    if cv_file and cv_file.filename:
        content = await cv_file.read()
        extracted, warning = extract_text_from_cv(cv_file.filename, content)
        source_filename = cv_file.filename
        if extracted:
            text_parts.append(extracted)
        if warning:
            parse_warning = warning

    cv_text = "\n\n".join(text_parts).strip()
    if not cv_text:
        url = "/career?error=missing_cv"
        if parse_warning:
            url += "&parse_warning=1"
        return RedirectResponse(url=url, status_code=303)

    brief = build_career_path_brief(cv_text, target_title.strip(), source_filename or None)
    return RedirectResponse(url=f"/career/briefs/{brief['id']}", status_code=303)


@router.get("/career/briefs/{brief_id}", response_class=HTMLResponse)
async def career_brief_page(request: Request, brief_id: int):
    profile = get_or_create_default_profile()
    brief_row = get_career_path_brief(brief_id)
    if not brief_row:
        raise HTTPException(status_code=404, detail="Career path brief not found")
    brief = brief_row["brief"]
    target_role_key = brief.get("matched_role", {}).get("role_key")
    refreshed_role = match_target_role(brief.get("target_title", ""))
    if refreshed_role.get("role_key") == "custom_goal" and brief.get("matched_role", {}).get("match_confidence") != "custom":
        brief["matched_role"] = refreshed_role
        target_role_key = refreshed_role["role_key"]
        brief["verdict"] = "unclear"
        brief["verdict_label"] = "Needs role evidence"
        brief["summary"] = (
            f"{brief.get('target_title', 'This target')} is outside the current AI/software role map. "
            "Start with role evidence, then choose the closest practical first step."
        )
    if brief.get("verdict") == "strong_wedge":
        brief["verdict_label"] = "Strong starting angle"
    if not brief.get("job_market"):
        brief["job_market"] = load_job_pipeline_market_snapshot(brief.get("target_title", ""), target_role_key)
    if brief.get("matched_role", {}).get("role_key") == "custom_goal":
        brief["job_market"] = mark_job_market_for_custom_goal(brief.get("job_market", {}), brief.get("target_title", ""))
    if not brief.get("expert_predictions"):
        brief["expert_predictions"] = build_expert_role_predictions(
            brief.get("target_title", ""),
            brief.get("matched_role", {}),
            brief.get("current_role", ""),
            brief.get("extracted_skills", []),
        )
    if not brief.get("role_impact_visual"):
        brief["role_impact_visual"] = build_role_impact_visual(
            brief.get("matched_role", {}),
            brief.get("transferable_skills", []),
            brief.get("missing_skills", []),
            brief.get("expert_predictions", {}),
            brief.get("job_market", {}),
        )
    if not brief.get("final_goal_route"):
        brief["final_goal_route"] = build_final_goal_route(
            brief.get("current_role", ""),
            brief.get("target_title", ""),
            brief.get("matched_role", {}),
            brief.get("transferable_skills", []),
            brief.get("missing_skills", []),
            brief.get("expert_predictions", {}),
        )
    plan = get_latest_plan(profile["id"], target_role_key)
    return templates.TemplateResponse(request, "career_brief.html", context={
        "profile": _decode_profile(profile),
        "brief_row": brief_row,
        "brief": brief,
        "plan": plan,
    })


@router.get("/career/roles", response_class=HTMLResponse)
async def career_roles(request: Request):
    profile = get_or_create_default_profile()
    recommendations = recommend_target_roles(profile["id"])
    return templates.TemplateResponse(request, "career_roles.html", context={
        "profile": _decode_profile(profile),
        "recommendations": recommendations,
    })


@router.get("/career/plan/{plan_id}", response_class=HTMLResponse)
async def career_plan(request: Request, plan_id: int):
    profile = get_or_create_default_profile()
    plan = get_latest_plan(profile["id"])
    if not plan or plan["id"] != plan_id:
        plan = get_latest_plan(profile["id"])
    target_role_key = plan.get("target_role_key") if plan else None
    return templates.TemplateResponse(request, "career_plan.html", context={
        "profile": _decode_profile(profile),
        "plan": plan,
        "path_context": get_ai_path_context(target_role_key),
        "impact_claims": get_career_impact_claims(target_role_key),
    })


@router.post("/career/plan/generate")
async def career_generate(request: Request):
    form = await request.form()
    target_role_key = str(form.get("target_role_key") or "")
    profile = get_or_create_default_profile()
    if target_role_key:
        generate_transition_plan(profile["id"], target_role_key)
    return RedirectResponse(url="/career", status_code=303)
