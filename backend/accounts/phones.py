import re

from django.core.exceptions import ValidationError


def normalize_ghana_phone(value):
    number = re.sub(r"[\s()-]", "", value.strip())
    if re.fullmatch(r"0[1-9][0-9]{8}", number):
        number = "+233" + number[1:]
    if not re.fullmatch(r"\+233[1-9][0-9]{8}", number):
        raise ValidationError("Enter a Ghana number such as 0241234567 or +233241234567.")
    return number


def normalize_account_phone(value):
    number = re.sub(r"[\s()-]", "", value.strip())
    if number.startswith(("0", "+233")):
        return normalize_ghana_phone(number)
    if not re.fullmatch(r"\+[1-9][0-9]{6,14}", number):
        raise ValidationError("Include the international country code, such as +44 or +233.")
    return number


def validate_account_phone(value):
    normalize_account_phone(value)
