"""Pronunciation API endpoints for managing user pronunciation dictionaries."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.middleware.auth import CurrentUser
from app.services import firestore
from app.agents.pronunciation_policy import (
    get_pronunciation_policy_agent,
    TermSuggestion,
)


router = APIRouter()


# Request/Response models

class PronunciationRuleRequest(BaseModel):
    """Request to add/update a pronunciation rule."""
    
    term: str = Field(min_length=1, max_length=100)
    pronunciation: str = Field(min_length=1, max_length=200)


class PronunciationRuleResponse(BaseModel):
    """Response for a pronunciation rule."""
    
    term: str
    pronunciation: str


class PronunciationDictionaryResponse(BaseModel):
    """Response containing the full pronunciation dictionary."""
    
    rules: list[PronunciationRuleResponse]
    total_rules: int


class TermSuggestionResponse(BaseModel):
    """Response for a term suggestion."""
    
    term: str
    category: str
    occurrences: int
    context_sample: str


class SuggestionsResponse(BaseModel):
    """Response containing term suggestions."""
    
    suggestions: list[TermSuggestionResponse]
    total_terms_found: int
    terms_already_in_dictionary: int


class ApplyPreviewRequest(BaseModel):
    """Request to preview pronunciation application."""
    
    text: str = Field(min_length=1, max_length=10000)


class ApplyPreviewResponse(BaseModel):
    """Response showing pronunciation application preview."""
    
    original_text: str
    modified_text: str
    applied_rules: list[PronunciationRuleResponse]
    text_changed: bool


class AffectedChunkResponse(BaseModel):
    """Response for an affected chunk."""
    
    chunk_id: str
    chapter_id: str
    term: str


class AffectedChunksResponse(BaseModel):
    """Response containing affected chunks."""
    
    affected_chunks: list[AffectedChunkResponse]
    total_affected: int


class BulkUpdateRequest(BaseModel):
    """Request to bulk update pronunciation rules."""
    
    rules: list[PronunciationRuleRequest]


class DeleteRulesRequest(BaseModel):
    """Request to delete multiple pronunciation rules."""
    
    terms: list[str]


# Endpoints

@router.get("/dictionary", response_model=PronunciationDictionaryResponse)
async def get_dictionary(user: CurrentUser) -> PronunciationDictionaryResponse:
    """
    Get user's pronunciation dictionary.
    
    Returns all pronunciation rules for the authenticated user.
    """
    dictionary = await firestore.get_user_pronunciation_dictionary(user.uid)
    
    rules = [
        PronunciationRuleResponse(term=term, pronunciation=pronunciation)
        for term, pronunciation in dictionary.items()
    ]
    
    return PronunciationDictionaryResponse(
        rules=rules,
        total_rules=len(rules),
    )


@router.post("/dictionary", response_model=PronunciationRuleResponse)
async def add_rule(
    request: PronunciationRuleRequest,
    user: CurrentUser,
) -> PronunciationRuleResponse:
    """
    Add or update a pronunciation rule.
    
    If the term already exists, its pronunciation will be updated.
    """
    await firestore.add_pronunciation_rule(
        uid=user.uid,
        term=request.term,
        pronunciation=request.pronunciation,
    )
    
    return PronunciationRuleResponse(
        term=request.term,
        pronunciation=request.pronunciation,
    )


@router.put("/dictionary/bulk", response_model=PronunciationDictionaryResponse)
async def bulk_update_rules(
    request: BulkUpdateRequest,
    user: CurrentUser,
) -> PronunciationDictionaryResponse:
    """
    Bulk update pronunciation rules.
    
    Adds or updates multiple rules at once.
    """
    # Get current dictionary
    dictionary = await firestore.get_user_pronunciation_dictionary(user.uid)
    
    # Update with new rules
    for rule in request.rules:
        dictionary[rule.term] = rule.pronunciation
    
    # Save updated dictionary
    await firestore.update_pronunciation_dictionary(user.uid, dictionary)
    
    rules = [
        PronunciationRuleResponse(term=term, pronunciation=pronunciation)
        for term, pronunciation in dictionary.items()
    ]
    
    return PronunciationDictionaryResponse(
        rules=rules,
        total_rules=len(rules),
    )


@router.delete("/dictionary/{term}")
async def delete_rule(term: str, user: CurrentUser) -> dict:
    """
    Delete a pronunciation rule.
    
    Removes the specified term from the user's dictionary.
    """
    # Check if rule exists
    dictionary = await firestore.get_user_pronunciation_dictionary(user.uid)
    
    if term not in dictionary:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "resource/not-found",
                "message": f"Pronunciation rule for '{term}' not found",
            },
        )
    
    await firestore.remove_pronunciation_rule(user.uid, term)
    
    return {"message": f"Pronunciation rule for '{term}' deleted"}


@router.post("/dictionary/delete-bulk")
async def bulk_delete_rules(
    request: DeleteRulesRequest,
    user: CurrentUser,
) -> dict:
    """
    Bulk delete pronunciation rules.
    
    Removes multiple terms from the user's dictionary.
    """
    dictionary = await firestore.get_user_pronunciation_dictionary(user.uid)
    
    deleted_count = 0
    for term in request.terms:
        if term in dictionary:
            del dictionary[term]
            deleted_count += 1
    
    await firestore.update_pronunciation_dictionary(user.uid, dictionary)
    
    return {
        "message": f"Deleted {deleted_count} pronunciation rules",
        "deleted_count": deleted_count,
    }


@router.post("/preview", response_model=ApplyPreviewResponse)
async def preview_application(
    request: ApplyPreviewRequest,
    user: CurrentUser,
) -> ApplyPreviewResponse:
    """
    Preview how pronunciation rules would be applied to text.
    
    Shows the original and modified text without actually processing.
    """
    agent = get_pronunciation_policy_agent()
    result = await agent.apply_user_dictionary(request.text, user.uid)
    
    return ApplyPreviewResponse(
        original_text=result.original_text,
        modified_text=result.modified_text,
        applied_rules=[
            PronunciationRuleResponse(term=r.term, pronunciation=r.pronunciation)
            for r in result.applied_rules
        ],
        text_changed=result.text_changed,
    )


@router.post("/suggestions", response_model=SuggestionsResponse)
async def get_suggestions(
    request: ApplyPreviewRequest,
    user: CurrentUser,
) -> SuggestionsResponse:
    """
    Get term suggestions from text.
    
    Analyzes text to identify potential terms that might need
    pronunciation customization (proper nouns, acronyms, etc.).
    """
    agent = get_pronunciation_policy_agent()
    dictionary = await firestore.get_user_pronunciation_dictionary(user.uid)
    
    result = agent.identify_potential_terms(request.text, dictionary)
    
    return SuggestionsResponse(
        suggestions=[
            TermSuggestionResponse(
                term=s.term,
                category=s.category,
                occurrences=s.occurrences,
                context_sample=s.context_sample,
            )
            for s in result.suggestions
        ],
        total_terms_found=result.total_terms_found,
        terms_already_in_dictionary=result.terms_already_in_dictionary,
    )


@router.get("/jobs/{job_id}/affected-chunks", response_model=AffectedChunksResponse)
async def get_affected_chunks(
    job_id: str,
    terms: str,  # Comma-separated list of terms
    user: CurrentUser,
) -> AffectedChunksResponse:
    """
    Get chunks affected by pronunciation rule changes.
    
    Used to determine which chunks need regeneration after
    pronunciation rules are modified.
    """
    # Parse terms from comma-separated string
    term_list = [t.strip() for t in terms.split(",") if t.strip()]
    
    if not term_list:
        return AffectedChunksResponse(
            affected_chunks=[],
            total_affected=0,
        )
    
    agent = get_pronunciation_policy_agent()
    result = await agent.find_affected_chunks(job_id, term_list)
    
    return AffectedChunksResponse(
        affected_chunks=[
            AffectedChunkResponse(
                chunk_id=c.chunk_id,
                chapter_id=c.chapter_id,
                term=c.term,
            )
            for c in result.affected_chunks
        ],
        total_affected=result.total_affected,
    )
