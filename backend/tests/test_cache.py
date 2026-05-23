import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
from cache import TranslationCache


def test_get_returns_none_on_miss():
    cache = TranslationCache()
    assert cache.get("python", "typescript", "def foo(): pass") is None


def test_set_and_get_round_trip():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    result = cache.get("python", "typescript", "def foo(): pass")
    assert result == "function foo(): void {}"


def test_different_target_lang_is_different_key():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    assert cache.get("python", "java", "def foo(): pass") is None


def test_different_source_lang_is_different_key():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    assert cache.get("ruby", "typescript", "def foo(): pass") is None


def test_different_code_is_different_key():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    assert cache.get("python", "typescript", "def bar(): pass") is None


def test_duplicate_set_does_not_raise():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    assert cache.get("python", "typescript", "def foo(): pass") == "function foo(): void {}"


def test_set_overwrites_existing_translation():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    cache.set("python", "typescript", "def foo(): pass", "function foo() {}")
    assert cache.get("python", "typescript", "def foo(): pass") == "function foo() {}"


def test_multiple_entries_independent():
    cache = TranslationCache()
    cache.set("python", "typescript", "def foo(): pass", "function foo(): void {}")
    cache.set("python", "java", "def foo(): pass", "void foo() {}")
    assert cache.get("python", "typescript", "def foo(): pass") == "function foo(): void {}"
    assert cache.get("python", "java", "def foo(): pass") == "void foo() {}"
