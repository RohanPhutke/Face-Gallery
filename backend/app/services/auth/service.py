from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.repositories.user_repository import UserRepository


class AuthService:
    """Handles creator registration, login, and JWT issuance."""

    def __init__(self, user_repo: UserRepository) -> None:
        self.user_repo = user_repo

    def register(self, email: str, password: str, name: str | None = None) -> tuple[User, str]:
        existing = self.user_repo.get_by_email(email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.")

        user = self.user_repo.create(
            email=email,
            password_hash=hash_password(password),
            name=name,
        )
        token = create_access_token(subject=str(user.id), extra_claims={"email": user.email})
        return user, token

    def login(self, email: str, password: str) -> tuple[User, str]:
        user = self.user_repo.get_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            raise AuthenticationError("Invalid email or password.")

        token = create_access_token(subject=str(user.id), extra_claims={"email": user.email})
        return user, token
