from aiogram import BaseMiddleware
from aiogram.types import Message


class CancelMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        if isinstance(event, Message) and (event.text or "").strip().lower() == "/cancel":
            state = data.get("state")
            if state is not None:
                await state.clear()
            await event.answer("عملیات لغو شد.")
            return None
        return await handler(event, data)
