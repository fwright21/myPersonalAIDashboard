# Phase 15 — Visual Final-Goal Route

**Output:** career briefs show the path from current role to final goal, not only the nearest matched role.

## Product Problem

The AI Career Path Brief can feel mixed because it answers too many things in text:

- current role risk
- next matched role
- AI expert predictions
- skills
- job-market evidence

The biggest conceptual problem: the matched role can look like the destination. For career transitions, it should often be the nearest credible wedge on the way to the final goal.

## Product Change

Every brief should make these explicit:

- **Final goal:** the job title the user entered
- **Nearest wedge:** the closest credible role/path from their current background
- **Direct jump:** how risky it is to apply straight for the final goal
- **Wedge route:** how to use the near-term role/project path to reach the final goal
- **Move-on criteria:** how the user knows they are ready for the next stage

## Visuals

Add visual interpretation, not decoration:

- route value shift graph
  - old linear route value
  - AI-specific proof value
- task exposure bars
  - automation exposure
  - future demand
- readiness snapshot
  - personal fit
  - skill gap
  - expert evidence
  - job-market proof

## UX Rules

- Put the final-goal route before detailed evidence.
- Keep expert evidence separate from Ground AI inference.
- Do not imply that expert forecasts equal job-market proof.
- Keep missing evidence visible.
- Avoid decorative graphics; every chart must answer a decision question.

## Implementation Checklist

- [x] Add role-impact visual data model
- [x] Add final-goal route model
- [x] Add fallback generation for older saved briefs
- [x] Add route-to-final-goal section
- [x] Add route-shift graph
- [x] Add task exposure and demand bars
- [x] Add readiness snapshot
