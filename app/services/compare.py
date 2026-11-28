from __future__ import annotations

from typing import Any


def _bullets(resume: dict[str, Any]) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    groups = list(resume.get("experiences", [])) + list(resume.get("projects", []))
    for group in groups:
        label = group.get("company") or group.get("name") or ""
        for bullet in group.get("bullets", []):
            text = bullet.get("text") if isinstance(bullet, dict) else str(bullet)
            text = (text or "").strip()
            if text:
                result.append({"label": label, "text": text})
    return result


def _skills(resume: dict[str, Any]) -> set[str]:
    tags: set[str] = set()
    for group in resume.get("skills", []):
        for item in group.get("items", []):
            value = (item or "").strip()
            if value:
                tags.add(value)
    return tags


def compare_resumes(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    left_bullets = _bullets(left)
    right_bullets = _bullets(right)
    left_texts = {b["text"] for b in left_bullets}
    right_texts = {b["text"] for b in right_bullets}

    added = [b for b in right_bullets if b["text"] not in left_texts]
    removed = [b for b in left_bullets if b["text"] not in right_texts]

    left_skills = _skills(left)
    right_skills = _skills(right)

    return {
        "summary": {
            "left": left.get("summary", ""),
            "right": right.get("summary", ""),
            "changed": left.get("summary", "") != right.get("summary", ""),
        },
        "bullets": {
            "added": added,
            "removed": removed,
            "kept": len(left_texts & right_texts),
            "left_count": len(left_bullets),
            "right_count": len(right_bullets),
        },
        "skills": {
            "added": sorted(right_skills - left_skills),
            "removed": sorted(left_skills - right_skills),
        },
    }