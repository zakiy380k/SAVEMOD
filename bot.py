from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, InputMediaVideo
from telegram.ext import (
    Application, 
    MessageHandler, 
    BusinessMessagesDeletedHandler, 
    filters, 
    ContextTypes, 
    CommandHandler,
    BusinessConnectionHandler 
)
from telegram.constants import ParseMode
from database import SessionLocal, User, Chat, Message, BotUser, BusinessConnection
from sqlalchemy.sql.functions import count
from sqlalchemy.exc import IntegrityError
from datetime import datetime

import os
import os.path 
import logging
import base64
import hashlib
from cryptography.fernet import Fernet # <-- НОВЫЙ ИМПОРТ

from datetime import datetime, UTC

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# --- КОНФИГУРАЦИЯ БЕЗОПАСНОСТИ ---
TOKEN = "8379986818:AAF5fUwesckxlCSOABKqa3zCXO8F_5svL_A" # Замените на ваш токен
MAX_DOWNLOAD_SIZE_MB = 20
MAX_FILE_SIZE_FOR_DOWNLOAD = MAX_DOWNLOAD_SIZE_MB * 1024 * 1024 
PROCESSED_MEDIA_GROUPS = set() 

# Глобальная переменная для объекта Fernet
cipher_suite = None

def initialize_cipher():
    """Инициализирует объект Fernet, используя ключ из переменной окружения или генерируя новый."""
    global cipher_suite
    # Получаем ключ шифрования из переменной окружения
    key = os.environ.get("ENCRYPTION_KEY")
    
    if key:
        try:
            # Декодируем base64 и проверяем длину
            Fernet(key.encode())
            cipher_suite = Fernet(key.encode())
            logger.info("🔐 Шифрование: Ключ успешно загружен из ENCRYPTION_KEY.")
            return
        except Exception as e:
            logger.error(f"❌ Шифрование: Неверный ключ в ENCRYPTION_KEY. Генерируем новый. Ошибка: {e}")
    
    # Если ключ не задан или неверен, генерируем новый
    new_key = Fernet.generate_key().decode()
    logger.warning("🔑 !!! ВНИМАНИЕ !!! Ключ шифрования НЕ НАЙДЕН/НЕВЕРЕН. Сгенерирован новый ключ:")
    logger.warning(f"🔑 НОВЫЙ КЛЮЧ: {new_key}")
    logger.warning("🔑 Пожалуйста, сохраните этот ключ и установите его как переменную окружения ENCRYPTION_KEY при следующем запуске.")
    cipher_suite = Fernet(new_key.encode())

def encrypt_text(text: str) -> str:
    """Шифрует строку, если инициализирован Fernet. Возвращает зашифрованную строку в base64."""
    if not cipher_suite or not text:
        return text
    try:
        encoded_text = text.encode()
        encrypted_text = cipher_suite.encrypt(encoded_text)
        return encrypted_text.decode()
    except Exception as e:
        logger.error(f"Ошибка шифрования: {e}")
        return text # В случае ошибки сохраняем текст как есть (НЕБЕЗОПАСНО, но лучше, чем ничего)

def decrypt_text(encrypted_text: str) -> str:
    """Дешифрует строку, если инициализирован Fernet. Возвращает исходную строку."""
    if not cipher_suite or not encrypted_text:
        return "" # Пустая строка, если нет текста
    try:
        encrypted_bytes = encrypted_text.encode()
        decrypted_bytes = cipher_suite.decrypt(encrypted_bytes)
        return decrypted_bytes.decode()
    except Exception as e:
        logger.error(f"Ошибка дешифрования: {e}. Возможно, использован неверный ключ.")
        # Возвращаем "расшифрованную" строку, чтобы избежать сбоя
        return f"[Не удалось расшифровать: {encrypted_text[:30]}...]"


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Логирует ошибки, вызванные обработчиками."""
    logger.error("Произошла ошибка при обработке обновления:", exc_info=context.error)
    if update and update.effective_user:
        try:
             await context.bot.send_message(
                chat_id=update.effective_user.id,
                text="⚠️ Произошла внутренняя ошибка. Мы уже работаем над ее устранением."
            )
        except Exception:
            pass


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает команду /start, сохраняет пользователя в БД и добавляет в таблицу BotUser."""
    # ... (Остальная логика start_command без изменений)
    user_data = update.effective_user
    session = SessionLocal()
    try:
        # Сохраняем/Обновляем пользователя в основную таблицу Users
        user = session.query(User).filter_by(user_id=user_data.id).first()
        if not user:
            user = User(
                user_id=user_data.id,
                username=user_data.username,
                first_name=user_data.first_name,
                last_name=user_data.last_name
            )
            session.add(user)
        else:
            # Обновляем данные пользователя
            user.username = user_data.username
            user.first_name = user_data.first_name
            user.last_name = user_data.last_name
        
        # **Сохраняем пользователя в отдельную таблицу BotUser**
        bot_user = session.query(BotUser).filter_by(user_id=user_data.id).first()
        if not bot_user:
            bot_user = BotUser(user_id=user_data.id)
            session.add(bot_user)
        
        session.commit()
        logger.info(f"Пользователь {user_data.id} сохранен/обновлен как BotUser.")
        
        await update.message.reply_text(
            text = f"<b>👋 Добро пожаловать!</b>",
            parse_mode=ParseMode.HTML
        )

        # --- Создание Inline-кнопки ---
        keyboard = [
            [InlineKeyboardButton("📚 Инструкция по подключению", url="https://teletype.in/@zakiiq/7Kq-TRuW_8a")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        # Отправка фото с кнопкой
        await update.message.reply_photo(
            photo=open("imgs/tutor.jpg", 'rb'),
            caption=f"<b>@SaveModByZaki_bot</b>",
            parse_mode=ParseMode.HTML,
            reply_markup=reply_markup
        )
    finally:
        session.close()


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # ... (логика stats_command без изменений)
    session = SessionLocal()
    try:
        total_users = session.query(User).count()
        total_bot_users = session.query(BotUser).count()
        total_messages = session.query(Message).count()
        total_chats = session.query(Chat).count()
        
        stats_text = (
            "📊 <b>Статистика SaveModByZaki_bot</b>\n"
            "════════════════════\n"
            f"👤 Общее число пользователей: <b>{total_users}</b>\n"
            f"🤖 Пользователей бота: <b>{total_bot_users}</b>\n"
            f"💬 Всего чатов: <b>{total_chats}</b>\n"
            f"📨 Сохранено сообщений: <b>{total_messages}</b>"
        )
        
        await update.message.reply_text(stats_text, parse_mode=ParseMode.HTML)
    finally:
        session.close()


async def log_and_save_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает все сообщения, сохраняет их в базу данных и скачивает медиафайлы, если они не превышают лимит."""
    effective_message = update.effective_message
    if not effective_message or effective_message.text and effective_message.text.startswith('/'):
        return

    session = SessionLocal()
    try:
        user_data = update.effective_user
        # Сохранение/обновление User (логика обновления данных пользователя)
        user = session.query(User).filter_by(user_id=user_data.id).first()
        if not user:
            user = User(user_id=user_data.id, username=user_data.username, first_name=user_data.first_name, last_name=user_data.last_name)
            session.add(user)
        else:
            user.username = user_data.username
            user.first_name = user_data.first_name
            user.last_name = user_data.last_name


        # Сохранение/обновление Chat
        chat_data = update.effective_chat
        chat = session.query(Chat).filter_by(chat_id=chat_data.id).first()
        if not chat:
            chat = Chat(chat_id=chat_data.id, title=chat_data.title or chat_data.full_name, type=chat_data.type)
            session.add(chat)
        session.commit() 

        # --- Блок для сбора данных сообщения и сохранения файла ---
        message_content = ""
        media_type = "unknown"
        
        file_id_to_save = None
        file_path_to_save = None 
        file_unique_id_to_save = None
        file_size_to_save = None
        mime_type_to_save = None
        media_group_id_to_save = effective_message.media_group_id 


        # Функция для обработки медиа и скачивания (с проверкой лимита)
        async def process_media(file_obj, media_name, folder, ext, message_caption=None):
            nonlocal file_id_to_save, file_path_to_save, file_unique_id_to_save, file_size_to_save, mime_type_to_save, message_content
            
            file_id_to_save = file_obj.file_id
            file_unique_id_to_save = file_obj.file_unique_id
            file_size_to_save = file_obj.file_size
            mime_type_to_save = getattr(file_obj, 'mime_type', None)

            size_note = ""
            
            if file_size_to_save and file_size_to_save <= MAX_FILE_SIZE_FOR_DOWNLOAD:
                try:
                    new_file = await context.bot.get_file(file_id_to_save)
                    os.makedirs(f"media/{folder}", exist_ok=True)
                    file_path_to_save = f"media/{folder}/{file_unique_id_to_save}{ext}" 
                    await new_file.download_to_drive(file_path_to_save)
                except Exception as e:
                    logger.warning(f"Ошибка при скачивании файла {file_id_to_save}: {e}")
                    file_path_to_save = None
                    size_note = f" (Ошибка скачивания)"
            else:
                file_path_to_save = None
                size_note = f" (Сохранено по file_id, размер >{MAX_DOWNLOAD_SIZE_MB}MB)"
                
            
            caption = message_caption if message_caption is not None else ""
            
            # Формирование message_content
            if media_name == "Фотография":
                 message_content = f"{caption}{size_note}"
            else:
                duration_info = f" (Длительность: {file_obj.duration}с)" if hasattr(file_obj, 'duration') and file_obj.duration else ""
                
                name_info = ""
                if media_name == "Документ" and hasattr(file_obj, 'file_name'):
                    name_info = f" Имя: {file_obj.file_name}"
                elif media_name == "Аудио" and hasattr(file_obj, 'title'):
                    name_info = f" {file_obj.performer} - {file_obj.title}"
                    
                if caption:
                    message_content = f"{media_name}: {caption}{name_info}{duration_info}{size_note}"
                else:
                    message_content = f"{media_name}{name_info}{duration_info}{size_note}"
                

        if effective_message.text:
            message_content = effective_message.text
            media_type = "text"
            
        elif effective_message.photo:
            media_type = "photo"
            file = effective_message.photo[-1] 
            await process_media(file, "Фотография", "photo", ".jpg", effective_message.caption)

        elif effective_message.video:
            media_type = "video"
            file = effective_message.video
            await process_media(file, "Видео", "video", ".mp4", effective_message.caption)

        elif effective_message.voice:
            media_type = "voice"
            file = effective_message.voice
            await process_media(file, "Голосовое сообщение", "voice", ".ogg")
            
        elif effective_message.video_note:
            media_type = "video_note"
            file = effective_message.video_note
            await process_media(file, "Видео-сообщение", "video_note", ".mp4")

        elif effective_message.document:
            media_type = "document"
            file = effective_message.document
            ext = os.path.splitext(file.file_name)[1] if file.file_name else ".dat"
            await process_media(file, "Документ", "document", ext, effective_message.caption)

        elif effective_message.audio:
            media_type = "audio"
            file = effective_message.audio
            ext = ".mp3" if not file.mime_type or 'mpeg' in file.mime_type else os.path.splitext(file.file_name)[1] if file.file_name else ".mp3"
            await process_media(file, "Аудио", "audio", ext, effective_message.caption)
            
        elif effective_message.animation:
            media_type = "animation"
            file = effective_message.animation
            await process_media(file, "Анимация", "animation", ".gif", effective_message.caption)

        elif effective_message.sticker:
            media_type = "sticker"
            file = effective_message.sticker
            message_content = f"Стикер: {file.emoji}"
            file_id_to_save = file.file_id
            file_unique_id_to_save = file.file_unique_id
            
        else:
            message_content = "Сообщение другого типа"
            media_type = effective_message.effective_attachment.__class__.__name__ if effective_message.effective_attachment else "other"

        # --- ШИФРОВАНИЕ ТЕКСТА ПЕРЕД СОХРАНЕНИЕМ ---
        encrypted_content = encrypt_text(message_content)

        # Создаем объект сообщения
        new_message = Message(
            message_id=effective_message.message_id,
            user_id=user.user_id,
            chat_id=chat.chat_id,
            text=encrypted_content, # <-- СОХРАНЯЕМ ЗАШИФРОВАННЫЙ ТЕКСТ
            media_type=media_type,
            timestamp=datetime.fromtimestamp(effective_message.date.timestamp(), UTC),
            file_id=file_id_to_save,
            file_path=file_path_to_save,
            file_unique_id=file_unique_id_to_save,
            file_size=file_size_to_save,
            mime_type=mime_type_to_save,
            media_group_id=media_group_id_to_save
        )
        session.add(new_message)
        session.commit()

        logger.info(
            f"Сохранено в БД (зашифровано): Пользователь (ID: {user.user_id}):\n "
            f"Тип: {media_type}, Содержание: {message_content[:30]}..."
        )
    except IntegrityError:
        session.rollback()
        logger.warning("Запись уже существует, откат транзакции.")
    except Exception as e:
        session.rollback()
        logger.error(f"Глобальная ошибка в log_and_save_message: {e}", exc_info=True)
    finally:
        session.close()

async def on_delete_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Отправляет уведомление об удалённом сообщении, восстанавливая медиафайлы и альбомы.
    """
    global PROCESSED_MEDIA_GROUPS

    deleted_info = update.deleted_business_messages
    if not deleted_info:
        return

    session = SessionLocal()
    try:
        chat_id = deleted_info.chat.id
        message_ids = deleted_info.message_ids
        business_connection_id = deleted_info.business_connection_id

        # 1. Находим получателей уведомлений
        allowed_connections = session.query(BusinessConnection).filter_by(is_active=1, connection_id=business_connection_id).all()
        allowed_user_ids = [conn.user_id for conn in allowed_connections]
        bot_users_to_notify = session.query(BotUser).filter(BotUser.user_id.in_(allowed_user_ids)).all()
        recipient_user_ids = [bu.user_id for bu in bot_users_to_notify]

        if not recipient_user_ids:
            return

        for message_id in message_ids:
            original_message = session.query(Message).filter_by(chat_id=chat_id, message_id=message_id).first()

            if original_message:
                author_id = original_message.user_id
                author = session.query(User).filter_by(user_id=author_id).first()
                author_name = author.first_name if author else "Неизвестный пользователь"
                author_link = f"tg://user?id={author_id}"
                
                # --- ДЕШИФРОВАНИЕ ТЕКСТА ---
                decrypted_text = decrypt_text(original_message.text)
                
                recoverable_media = ["photo", "video", "voice", "video_note", "document", "audio", "animation", "sticker"]
                
                # --- Блок для восстановления МЕДИАГРУПП ---
                if original_message.media_group_id:
                    media_group_id = original_message.media_group_id
                    
                    if media_group_id in PROCESSED_MEDIA_GROUPS:
                        continue
                        
                    media_group_messages = session.query(Message).filter_by(
                        chat_id=chat_id,
                        media_group_id=media_group_id
                    ).order_by(Message.message_id).all()
                    
                    if not media_group_messages:
                        continue

                    input_media = []
                    # 2. Формируем список объектов InputMedia
                    for i, msg in enumerate(media_group_messages):
                        if msg.media_type in ["photo", "video"]:
                            # Дешифруем текст для подписи
                            decrypted_caption = decrypt_text(msg.text)
                            
                            # Подпись только для первого элемента
                            caption = decrypted_caption if i == 0 else None
                            
                            file_id = msg.file_id
                            if not file_id:
                                continue

                            if msg.media_type == "photo":
                                input_media.append(InputMediaPhoto(media=file_id, caption=caption, parse_mode=ParseMode.HTML))
                            elif msg.media_type == "video":
                                input_media.append(InputMediaVideo(media=file_id, caption=caption, parse_mode=ParseMode.HTML))
                    
                    
                    if input_media:
                        # Общий текст уведомления для альбома
                        notification_text = (
                            f"🗑 <b>Восстановлен удалённый АЛЬБОМ</b>\n"
                            f'От: <b><a href="{author_link}">{author_name}</a></b>\n'
                            f"<b>@SaveModByZaki_bot</b>"
                        )
                        
                        for recipient_id in recipient_user_ids:
                            try:
                                await context.bot.send_message(chat_id=recipient_id, text=notification_text, parse_mode=ParseMode.HTML)
                                await context.bot.send_media_group(chat_id=recipient_id, media=input_media)
                                
                                PROCESSED_MEDIA_GROUPS.add(media_group_id)
                                logger.info(f"Отправлено (ВОССТАНОВЛЕН АЛЬБОМ) пользователю бота {recipient_id}.")
                            except Exception as e:
                                logger.error(f"Не удалось отправить ВОССТАНОВЛЕННЫЙ АЛЬБОМ пользователю бота {recipient_id}: {e}", exc_info=True)
                        continue

                # --- Блок для восстановления одиночных медиа ---
                
                is_file_local = original_message.file_path and os.path.exists(original_message.file_path)
                is_file_remotely_saved = original_message.file_id and original_message.media_type in recoverable_media

                if original_message.media_type in recoverable_media and (is_file_local or is_file_remotely_saved):
                    
                    media_kwarg = {}
                    media_type = original_message.media_type
                    
                    # Определение метода отправки и ключа для файла
                    if media_type == "voice":
                        send_method, file_key, media_type_name = context.bot.send_voice, 'voice', 'голосовое сообщение'
                    elif media_type == "video_note":
                        send_method, file_key, media_type_name = context.bot.send_video_note, 'video_note', 'видеосообщение'
                    elif media_type == "photo":
                        send_method, file_key, media_type_name = context.bot.send_photo, 'photo', 'фотографию'
                    elif media_type == "video":
                        send_method, file_key, media_type_name = context.bot.send_video, 'video', 'видео'
                    elif media_type == "document":
                        send_method, file_key, media_type_name = context.bot.send_document, 'document', 'документ'
                    elif media_type == "audio": 
                        send_method, file_key, media_type_name = context.bot.send_audio, 'audio', 'аудио'
                    elif media_type == "animation": 
                        send_method, file_key, media_type_name = context.bot.send_animation, 'animation', 'анимацию'
                    elif media_type == "sticker": 
                        send_method, file_key, media_type_name = context.bot.send_sticker, 'sticker', 'стикер'
                        is_file_local = False 
                        
                    else:
                        continue 

                    # Общий текст уведомления
                    notification_text = (
                        f"🗑 <b>Восстановлено удалённое {media_type_name}</b>\n"
                        f'От: <b><a href="{author_link}">{author_name}</a></b>\n'
                        f"<b>@SaveModByZaki_bot</b>\n\n"
                        f"Содержание: {decrypted_text}" # <-- ИСПОЛЬЗУЕМ ДЕШИФРОВАННЫЙ ТЕКСТ
                    )
                    
                    is_separate_info = media_type in ["video_note", "sticker"]
                    
                    caption_to_send_with_media = notification_text if not is_separate_info else None
                    info_message_text = notification_text if is_separate_info else None

                    file_source = original_message.file_path if is_file_local else original_message.file_id
                    
                    if not file_source: 
                        continue
                        
                    for recipient_id in recipient_user_ids:
                        try:
                            if is_file_local:
                                with open(file_source, 'rb') as media_file:
                                    media_kwarg[file_key] = media_file
                                    
                                    if caption_to_send_with_media:
                                        media_kwarg['caption'] = caption_to_send_with_media
                                        media_kwarg['parse_mode'] = ParseMode.HTML

                                    await send_method(chat_id=recipient_id, **media_kwarg)
                            
                            elif is_file_remotely_saved:
                                media_kwarg[file_key] = file_source 
                                
                                if caption_to_send_with_media:
                                    media_kwarg['caption'] = caption_to_send_with_media
                                    media_kwarg['parse_mode'] = ParseMode.HTML
                                
                                await send_method(chat_id=recipient_id, **media_kwarg)
                            
                            # Отправляем отдельное сообщение для video_note и sticker
                            if info_message_text:
                                await context.bot.send_message(
                                    chat_id=recipient_id,
                                    text=info_message_text,
                                    parse_mode=ParseMode.HTML
                                )
                                    
                            logger.info(f"Отправлено (ВОССТАНОВЛЕНО {media_type_name}) пользователю бота {recipient_id}.")
                        except Exception as e:
                            logger.error(f"Не удалось отправить ВОССТАНОВЛЕННОЕ {media_type_name} пользователю бота {recipient_id}: {e}", exc_info=True)

                # --- Обработка текстовых сообщений ---
                else:
                    original_message_text = decrypted_text if decrypted_text else f"Сообщение типа: {original_message.media_type}"
                    
                    notification_text = (
                        f"🗑 Это сообщение было удалено\n\n"
                        f'<blockquote><b><a href="{author_link}">{author_name}</a></b>\n'
                        f"{original_message_text}</blockquote>\n"
                        f"@SaveModByZaki_bot"
                    )
                    
                    # Отправляем текстовое уведомление каждому получателю
                    for recipient_id in recipient_user_ids:
                        try:
                            await context.bot.send_message(chat_id=recipient_id, text=notification_text, parse_mode=ParseMode.HTML)
                        except Exception as e:
                            logger.error(f"Не удалось отправить уведомление пользователю бота {recipient_id}: {e}")
            else:
                logger.warning(f"Сообщение с ID {message_id} в бизнес-чате {chat_id} не найдено в БД.")
    except Exception as e:
        logger.error(f"Глобальная ошибка в on_delete_message: {e}", exc_info=True)
    finally:
        session.close()


async def handle_business_connection(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # ... (логика handle_business_connection без изменений)
    business_connection = update.business_connection
    if not business_connection or not hasattr(business_connection, 'user'):
        logger.warning("Получено обновление без business_connection или user.")
        return
        
    user = business_connection.user

    session = SessionLocal()
    try:
        db_conn = session.query(BusinessConnection).filter_by(user_id=user.id).first()

        if business_connection.is_enabled:
            can_reply = 0
            if business_connection.rights and business_connection.rights.can_reply:
                can_reply = 1
            
            if db_conn:
                db_conn.connection_id = business_connection.id 
                db_conn.can_reply = can_reply
                db_conn.is_active = 1
                db_conn.chat_id = None
            else:
                db_conn = BusinessConnection(
                    connection_id=business_connection.id,
                    user_id=user.id,
                    can_reply=can_reply,
                    is_active=1,
                    chat_id=None
                )
                session.add(db_conn)

            session.commit()

            if can_reply:
                msg = f"✅ Бот успешно подключён к вашему бизнес-аккаунту, {user.full_name}! Разрешено отвечать."
            else:
                msg = f"⚠️ Бот подключён, но не имеет разрешения на ответы. Проверьте настройки."

            await context.bot.send_message(chat_id=business_connection.user_chat_id, text=msg)
            logger.info(f"✅ BusinessConnection сохранён/обновлён: {db_conn}")

        else:
            # Отключаем соединение
            if db_conn:
                db_conn.is_active = 0
                session.commit()

            msg = f"🔌 Бот отключён от бизнес-аккаунта, {user.full_name}."
            await context.bot.send_message(chat_id=business_connection.user_chat_id, text=msg)
            logger.info(f"❌ BusinessConnection отключен для пользователя {user.id}")

    finally:
        session.close()


def main() -> None:
    """Запускает бота."""
    # Инициализация шифровальщика до запуска polling
    initialize_cipher()

    application = Application.builder().token(TOKEN).build()

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("stats", stats_command))
    application.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, log_and_save_message))
    application.add_handler(BusinessMessagesDeletedHandler(on_delete_message))
    application.add_handler(BusinessConnectionHandler(handle_business_connection)) 
    
    # Регистрация глобального обработчика ошибок
    application.add_error_handler(error_handler)

    logger.info("Бот запущен. Ожидание обновлений...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()