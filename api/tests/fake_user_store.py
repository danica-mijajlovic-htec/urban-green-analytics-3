from types import SimpleNamespace


class FakeUserStore:
    def __init__(self):
        self.users: dict[str, SimpleNamespace] = {}

    def add(self, **values) -> SimpleNamespace:
        user = SimpleNamespace(is_deleted=False, **values)
        self.users[user.email] = user
        return user

    def find_user_by_email(self, email):
        user = self.users.get(email)
        return user if user and not user.is_deleted else None
