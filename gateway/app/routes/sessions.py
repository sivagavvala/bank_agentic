from fastapi import APIRouter, HTTPException, Request

from app.services.session_store import SessionData

router = APIRouter()


@router.post("/api/sessions", response_model=SessionData)
async def create_session(request: Request) -> SessionData:
    """Starts a fresh session for the authenticated customer — backs the
    chat UI's "New chat" button."""
    auth_context = request.state.auth_context
    return await request.app.state.session_store.create_session(auth_context.customer_id)


@router.get("/api/sessions/{session_id}", response_model=SessionData)
async def get_session(session_id: str, request: Request) -> SessionData:
    auth_context = request.state.auth_context
    session = await request.app.state.session_store.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.customer_id != auth_context.customer_id:
        raise HTTPException(status_code=403, detail="Session does not belong to the authenticated customer")
    return session


@router.delete("/api/sessions/{session_id}", status_code=204)
async def delete_session(session_id: str, request: Request) -> None:
    auth_context = request.state.auth_context
    session = await request.app.state.session_store.get_session(session_id)
    if session is not None and session.customer_id != auth_context.customer_id:
        raise HTTPException(status_code=403, detail="Session does not belong to the authenticated customer")
    await request.app.state.session_store.delete_session(session_id)
