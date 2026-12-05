from arcade import setting

MIN_PASSWORD = 10
MAX_PASSWORD = 256
USERNAME_PATTERN = r"[A-Za-z0-9_]{3,20}"
RESERVED_NAMES = {
    "admin", "administrator", "root", "moderator", "mod", "system", "support", "staff",
    "gateway", "api", "null", "undefined", "anonymous", "arcade",
}
OFFENSIVE_PARTS = {"fuck", "shit", "bitch", "cunt", "nazi", "hitler", "rape", "nigg", "fag", "slut", "whore"}
COMMON_PASSWORDS = {
    "password123", "password1234", "1234567890", "12345678910", "0987654321", "qwertyuiop",
    "qwerty12345", "1q2w3e4r5t", "iloveyou123", "passwordpassword", "abcdefghij", "1111111111",
    "aaaaaaaaaa", "letmein1234", "welcome1234", "football123", "baseball123", "sunshine123",
    "princess123", "dragon12345", "monkey12345", "superman123", "trustno1234", "administrator",
    "changeme123", "qwertyuiop123", "asdfghjkl1", "zxcvbnm123", "p@ssw0rd123", "password!23",
}
RESET_MINUTES = 30
SITE_URL = setting("SITE_URL", "http://localhost:3100")

ACCESS_MINUTES = 15
REFRESH_DAYS = 7
JWT_ALGORITHM = "HS256"
ACCESS_COOKIE = "arcade_access"
REFRESH_COOKIE = "arcade_refresh"
COOKIE_SECURE = setting("COOKIE_SECURE", "true").lower() != "false"
COOKIE_SAMESITE = "lax"
TRUSTED_PROXIES = {ip.strip() for ip in setting("TRUSTED_PROXIES", "").split(",") if ip.strip()}

LIMITS = {
    "login": (5, 900),
    "register": (10, 3600),
    "forgot": (3, 3600),
    "refresh": (30, 60),
    "action": (30, 60),
    "new_game": (10, 3600),
    "leaderboard": (60, 60),
}
DAILY_TOKEN_BUDGET = 200_000
