from pwdlib import PasswordHash

# Argon2id with pwdlib's recommended settings. The seed step and login
# share this one object, so a hash is checked by the code that made it.
password_hash = PasswordHash.recommended()
