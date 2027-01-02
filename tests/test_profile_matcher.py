from src.profile_matcher import score_profile_match


def test_explicit_required_skills_have_more_weight_than_preferred_skills():
    result = score_profile_match(
        {"title": "Python Backend Developer",
         "summary": "Must have Python and Docker. PostgreSQL is nice to have."},
        {"skills": "Python"},
    )
    assert result["matched_required_skills"] == ["Python"]
    assert result["missing_required_skills"] == ["Docker"]
    assert result["missing_preferred_skills"] == ["PostgreSQL"]
    assert result["required_coverage"] == 50
    assert result["requirement_score"] == 43
    assert result["score"] == 100
    assert result["confidence"] == "high"


def test_skill_aliases_are_canonicalised_in_the_candidate_profile():
    result = score_profile_match(
        {"title": "PostgreSQL Developer", "summary": "C++ and Kubernetes are required."},
        {"skills": "Postgres, cpp, K8s"},
    )
    assert result["matched_skills"] == ["PostgreSQL", "C++", "Kubernetes"]
    assert result["missing_requirement_skills"] == []
    assert result["requirement_score"] == 100


def test_sparse_job_text_does_not_invent_missing_requirements():
    result = score_profile_match(
        {"title": "Project Coordinator", "summary": "Communication and planning"},
        {"skills": "Python, Docker"},
    )
    assert result["method"] == "profile_overlap"
    assert result["confidence"] == "low"
    assert result["missing_requirement_skills"] == []
    assert result["requirement_score"] is None


def test_title_skill_matches_are_explicitly_prioritised():
    result = score_profile_match(
        {"title": "Python Developer", "summary": "Join our engineering team."},
        {"skills": "Python"},
    )
    assert result["matched_required_skills"] == ["Python"]
    assert result["required_coverage"] == 100
    assert result["requirement_score"] == 100


def test_negative_requirement_wording_does_not_mark_skills_as_required():
    result = score_profile_match(
        {
            "title": "Backend Developer",
            "summary": (
                "Python is not required. Docker is required. "
                "PostgreSQL is preferred but not required."
            ),
        },
        {"skills": "Python, Docker"},
    )
    assert result["required_skills"] == ["Docker"]
    assert result["matched_required_skills"] == ["Docker"]
    assert result["missing_required_skills"] == []
    assert result["preferred_skills"] == ["PostgreSQL"]
    assert result["missing_preferred_skills"] == ["PostgreSQL"]


def test_contrast_clauses_are_classified_for_the_relevant_skill():
    result = score_profile_match(
        {
            "title": "Backend Developer",
            "summary": "Python is not required but Docker is required.",
        },
        {"skills": "Python"},
    )
    assert result["required_skills"] == ["Docker"]
    assert result["missing_required_skills"] == ["Docker"]
    assert "Python" not in result["required_skills"]


def test_turkish_negative_and_preferred_requirement_phrases():
    result = score_profile_match(
        {
            "title": "Backend Developer",
            "summary": (
                "Python zorunlu değildir. Docker gereklidir. "
                "PostgreSQL tercih sebebidir ancak zorunlu değil."
            ),
        },
        {"skills": "Docker"},
    )
    assert result["required_skills"] == ["Docker"]
    assert result["missing_required_skills"] == []
    assert result["preferred_skills"] == ["PostgreSQL"]
