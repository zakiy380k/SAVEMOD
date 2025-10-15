from sqlalchemy import BigInteger, create_engine, Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

# Создаем движок базы данных. Используем SQLite.
engine = create_engine('sqlite:///bot_database.db')

# Создаем базовый класс для декларативных моделей
Base = declarative_base()

# Определяем модель (таблицу) для пользователей
class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, unique=True, nullable=False) # Изменено
    username = Column(String)
    first_name = Column(String)
    last_name = Column(String)

    # Определяем отношение с таблицей сообщений
    messages = relationship("Message", back_populates="user")

    def __repr__(self):
        return f"<User(user_id={self.user_id}, username='{self.username}')>"

# Определяем модель (таблицу) для чатов
class Chat(Base):
    __tablename__ = 'chats'

    id = Column(Integer, primary_key=True)
    chat_id = Column(BigInteger, unique=True, nullable=False) # Изменено
    title = Column(String)
    type = Column(String)

    # Определяем отношение с таблицей сообщений
    messages = relationship("Message", back_populates="chat")

    def __repr__(self):
        return f"<Chat(chat_id={self.chat_id}, title='{self.title}')>"

# Определяем модель (таблицу) для сообщений
class Message(Base):
    __tablename__ = 'messages'

    id = Column(Integer, primary_key=True)
    message_id = Column(Integer, nullable=False)
    user_id = Column(BigInteger, ForeignKey('users.user_id')) # Изменено
    chat_id = Column(BigInteger, ForeignKey('chats.chat_id')) # Изменено
    text = Column(String)
    media_type = Column(String)  # Например, 'text', 'photo', 'voice'
    timestamp = Column(DateTime, default=datetime.utcnow)

    file_path = Column(String, nullable=True)
    file_id = Column(String, nullable=True)

    media_group_id = Column(String, nullable=True) # <-- ЭТО ДОЛЖНО БЫТЬ


    # НОВЫЕ ПОЛЯ
    file_unique_id = Column(String, nullable=True)
    file_size = Column(BigInteger, nullable=True)
    mime_type = Column(String, nullable=True)

    # Определяем отношение с таблицами пользователей и чатов
    user = relationship("User", back_populates="messages")
    chat = relationship("Chat", back_populates="messages")

    def __repr__(self):
        return f"<Message(message_id={self.message_id}, user_id={self.user_id}, chat_id={self.chat_id})>"


class BotUser(Base):
    __tablename__ = 'bot_users'

    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, unique=True, nullable=False) # Изменено
    
    def __repr__(self):
        return f"<BotUser(user_id={self.user_id})>"

class BusinessConnection(Base):
    __tablename__ = 'business_connections'

    id = Column(Integer, primary_key=True)
    connection_id = Column(String, unique=True, nullable=False)  # ID бизнес-соединения
    user_id = Column(BigInteger, nullable=False)  # Telegram ID пользователя (Изменено)
    can_reply = Column(Integer, default=0)  # 1 — можно отвечать, 0 — нельзя
    is_active = Column(Integer, default=1)  # 1 — активно, 0 — отключено
    chat_id = Column(BigInteger, nullable=True) # Оставляем BigInteger.


    def __repr__(self):
        return f"<BusinessConnection(user_id={self.user_id}, can_reply={self.can_reply}, active={self.is_active})>"


# Создаем таблицы в базе данных
Base.metadata.create_all(engine)

# Создаем фабрику сессий
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)