"""AI 도우미 대화 저장. 모든 조회는 로그인한 계정의 대화로 한정한다."""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import assistant, trade
from .common import claim
from .db import get_db
from .models import ChatMessage, ChatSession, User
from .security import current_user

router = APIRouter(prefix="/api")


class AskIn(BaseModel):
    text: str = Field(min_length=2, max_length=300)
    chat_id: int | None = None


def own_chat(db: Session, user: User, chat_id: int) -> ChatSession:
    chat = db.get(ChatSession, chat_id)
    if not chat or chat.user_id != user.id:  # 남의 대화는 있는지도 알려주지 않는다.
        raise HTTPException(404, "대화를 찾을 수 없습니다.")
    return chat


def message_out(m: ChatMessage) -> dict:
    return {"id": m.id, "question": m.question, "answer": json.loads(m.answer), "used": m.used}


@router.post("/assistant")
def ask(body: AskIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    chat = own_chat(db, user, body.chat_id) if body.chat_id else None
    answer = jsonable_encoder(assistant.ask(db, user, body.text))  # 권한이 없으면 저장 전에 거절된다.
    if not chat:
        chat = ChatSession(user_id=user.id, title=body.text.strip()[:40])
        db.add(chat)
    chat.updated_at = datetime.now()
    message = ChatMessage(question=body.text, answer=json.dumps(answer, ensure_ascii=False))
    chat.messages.append(message)
    db.commit()
    return {**answer, "chat_id": chat.id, "message_id": message.id}


@router.get("/chats")
def chats(db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = select(ChatSession).where(ChatSession.user_id == user.id).order_by(ChatSession.updated_at.desc()).limit(100)
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in db.scalars(query)]


@router.get("/chats/{chat_id}")
def chat(chat_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    found = own_chat(db, user, chat_id)
    return {"id": found.id, "title": found.title, "messages": [message_out(m) for m in found.messages]}


@router.delete("/chats/{chat_id}", status_code=204)
def remove(chat_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.delete(own_chat(db, user, chat_id))
    db.commit()


@router.post("/chats/messages/{message_id}/confirm", status_code=201)
def confirm(message_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """저장해 둔 초안을 등록한다. 지난 대화에서 다시 눌러도 한 번만 만들어진다."""
    message = db.get(ChatMessage, message_id)
    if not message:
        raise HTTPException(404, "대화를 찾을 수 없습니다.")
    own_chat(db, user, message.session_id)
    draft = json.loads(message.answer).get("draft")
    if not draft:
        raise HTTPException(422, "등록할 초안이 없습니다.")
    claim(db, ChatMessage, message.id, ChatMessage.used.is_(False), used=True)
    # 화면에서 직접 등록할 때와 같은 검증(권한, 단가, 승인)을 거치고 함께 commit된다.
    body = trade.OrderIn(partner_id=draft["partner_id"], lines=draft["lines"])
    return trade.create_order(draft["kind"], body, db, user)
