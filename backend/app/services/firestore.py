"""Firestore service for database operations."""

from typing import Any
from google.cloud import firestore

from app.config import settings


# Firestore client singleton
_db: firestore.Client | None = None


def get_firestore_client() -> firestore.Client:
    """Get or initialize Firestore client."""
    global _db
    if _db is None:
        _db = firestore.Client(project=settings.firebase_project_id)
    return _db


# Collection references
def users_collection() -> firestore.CollectionReference:
    """Get users collection reference."""
    return get_firestore_client().collection("users")


def books_collection() -> firestore.CollectionReference:
    """Get books collection reference."""
    return get_firestore_client().collection("books")


def jobs_collection() -> firestore.CollectionReference:
    """Get jobs collection reference."""
    return get_firestore_client().collection("jobs")


def voices_collection() -> firestore.CollectionReference:
    """Get voices collection reference."""
    return get_firestore_client().collection("voices")


# User operations
async def get_user(uid: str) -> dict[str, Any] | None:
    """Get user document by UID."""
    doc = users_collection().document(uid).get()
    if doc.exists:
        return doc.to_dict()
    return None


async def update_user(uid: str, data: dict[str, Any]) -> None:
    """Update user document (creates if doesn't exist)."""
    users_collection().document(uid).set(data, merge=True)


async def get_user_pronunciation_dictionary(uid: str) -> dict[str, str]:
    """Get user's pronunciation dictionary."""
    user = await get_user(uid)
    if user:
        return user.get("pronunciationDictionary", {})
    return {}


async def update_pronunciation_dictionary(
    uid: str, dictionary: dict[str, str]
) -> None:
    """Update user's pronunciation dictionary."""
    await update_user(uid, {"pronunciationDictionary": dictionary})


async def add_pronunciation_rule(uid: str, term: str, pronunciation: str) -> None:
    """Add a single pronunciation rule to user's dictionary."""
    dictionary = await get_user_pronunciation_dictionary(uid)
    dictionary[term] = pronunciation
    await update_pronunciation_dictionary(uid, dictionary)


async def remove_pronunciation_rule(uid: str, term: str) -> None:
    """Remove a pronunciation rule from user's dictionary."""
    dictionary = await get_user_pronunciation_dictionary(uid)
    if term in dictionary:
        del dictionary[term]
        await update_pronunciation_dictionary(uid, dictionary)


# Book operations
async def create_book(
    book_id: str,
    owner_id: str,
    title: str,
    author: str | None,
    pdf_path: str,
) -> dict[str, Any]:
    """Create a new book document."""
    from datetime import datetime, timezone
    
    now = datetime.now(timezone.utc)
    book_data = {
        "id": book_id,
        "ownerId": owner_id,
        "title": title,
        "author": author,
        "status": "UPLOADING",
        "pdfPath": pdf_path,
        "coverUrl": None,
        "createdAt": now,
        "updatedAt": now,
    }
    books_collection().document(book_id).set(book_data)
    return book_data


async def get_book(book_id: str) -> dict[str, Any] | None:
    """Get book document by ID."""
    doc = books_collection().document(book_id).get()
    if doc.exists:
        return doc.to_dict()
    return None


async def update_book(book_id: str, data: dict[str, Any]) -> None:
    """Update book document."""
    from datetime import datetime, timezone
    
    data["updatedAt"] = datetime.now(timezone.utc)
    books_collection().document(book_id).update(data)


async def get_user_books(owner_id: str) -> list[dict[str, Any]]:
    """Get all books owned by a user."""
    docs = books_collection().where("ownerId", "==", owner_id).stream()
    return [doc.to_dict() for doc in docs]


async def get_public_books(
    status: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Get public books, optionally filtered by status."""
    query = books_collection()
    
    # Filter by status if provided
    if status:
        query = query.where("status", "==", status)
    
    # Order by creation date (newest first) and limit
    query = query.order_by("createdAt", direction=firestore.Query.DESCENDING).limit(limit)
    
    docs = query.stream()
    return [doc.to_dict() for doc in docs]


async def update_book_status(book_id: str, status: str) -> None:
    """Update book status (convenience method for conversion completion)."""
    await update_book(book_id, {"status": status})


async def is_book_owner(book_id: str, user_id: str) -> bool:
    """Check if a user owns a book."""
    book = await get_book(book_id)
    if book is None:
        return False
    return book.get("ownerId") == user_id


# Chapter operations
def chapters_collection(book_id: str) -> firestore.CollectionReference:
    """Get chapters subcollection reference for a book."""
    return books_collection().document(book_id).collection("chapters")


async def get_chapters(book_id: str) -> list[dict[str, Any]]:
    """Get all chapters for a book, sorted by order."""
    docs = chapters_collection(book_id).order_by("order").stream()
    return [doc.to_dict() for doc in docs]


async def get_chapter(book_id: str, chapter_id: str) -> dict[str, Any] | None:
    """Get a specific chapter by ID."""
    doc = chapters_collection(book_id).document(chapter_id).get()
    if doc.exists:
        return doc.to_dict()
    return None


async def create_chapter(
    book_id: str,
    chapter_id: str,
    title: str,
    start_page: int,
    end_page: int,
    order: int,
) -> dict[str, Any]:
    """Create a new chapter document."""
    from datetime import datetime, timezone
    
    now = datetime.now(timezone.utc)
    chapter_data = {
        "id": chapter_id,
        "bookId": book_id,
        "title": title,
        "startPage": start_page,
        "endPage": end_page,
        "audioPath": None,
        "duration": None,
        "order": order,
        "createdAt": now,
    }
    chapters_collection(book_id).document(chapter_id).set(chapter_data)
    return chapter_data


async def update_chapter(
    book_id: str,
    chapter_id: str,
    data: dict[str, Any],
) -> None:
    """Update a chapter document."""
    chapters_collection(book_id).document(chapter_id).update(data)


async def delete_all_chapters(book_id: str) -> None:
    """Delete all chapters for a book."""
    docs = chapters_collection(book_id).stream()
    for doc in docs:
        doc.reference.delete()


# Voice operations
async def create_voice(
    voice_id: str,
    owner_id: str,
    name: str,
    elevenlabs_voice_id: str,
    is_demo: bool = False,
) -> dict[str, Any]:
    """Create a new voice document."""
    from datetime import datetime, timezone
    
    now = datetime.now(timezone.utc)
    voice_data = {
        "id": voice_id,
        "ownerId": owner_id,
        "name": name,
        "elevenLabsVoiceId": elevenlabs_voice_id,
        "isDemo": is_demo,
        "createdAt": now,
    }
    voices_collection().document(voice_id).set(voice_data)
    return voice_data


async def get_voice(voice_id: str) -> dict[str, Any] | None:
    """Get voice document by ID."""
    doc = voices_collection().document(voice_id).get()
    if doc.exists:
        return doc.to_dict()
    return None


async def get_user_voices(owner_id: str) -> list[dict[str, Any]]:
    """Get all voices owned by a user."""
    docs = voices_collection().where("ownerId", "==", owner_id).stream()
    return [doc.to_dict() for doc in docs]


async def get_demo_voices() -> list[dict[str, Any]]:
    """Get all demo voices."""
    docs = voices_collection().where("isDemo", "==", True).stream()
    return [doc.to_dict() for doc in docs]


async def delete_voice(voice_id: str) -> None:
    """Delete a voice document."""
    voices_collection().document(voice_id).delete()


async def is_voice_owner(voice_id: str, user_id: str) -> bool:
    """Check if a user owns a voice."""
    voice = await get_voice(voice_id)
    if voice is None:
        return False
    return voice.get("ownerId") == user_id
