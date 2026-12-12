"""Korona-derived voice layer: Telegram voice <-> text, exact-item and speakability rules.

TTS/STT provider calls stay behind the Voice class; pure rules are testable
without network, ffmpeg or credentials.
"""
