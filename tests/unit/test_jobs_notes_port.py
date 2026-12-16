"""Ported Korona notes tests (jobs.notes)."""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("packages/jobs", "packages/persona"):
    if str(ROOT_DIR / pkg) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR / pkg))

from jobs.notes import NotesSkill, NotesStore  # noqa: E402

A, B = 111, 222


async def test_notes_add_list_edit_delete_and_per_user_isolation():
    n = NotesSkill(NotesStore())
    assert "رقم 1" in await n.try_handle(A, "سجل ملاحظة: اشتري حليب")
    assert "رقم 2" in await n.try_handle(A, "ملاحظة: اتصل بسامر")
    assert "رقم 1" in await n.try_handle(B, "دون ملاحظة اجتماع الخميس")  # B has their own numbering
    la = await n.try_handle(A, "شو ملاحظاتي")
    assert "اشتري حليب" in la and "اتصل بسامر" in la and "اجتماع" not in la
    assert "عدلت ملاحظة 1" in await n.try_handle(A, "عدل ملاحظة 1: اشتري حليب وخبز")
    assert "حليب وخبز" in await n.try_handle(A, "ملاحظاتي")
    assert "حذفت ملاحظة 2" in await n.try_handle(A, "احذف ملاحظة 2")
    assert "ما في" in await n.try_handle(A, "احذف ملاحظة 9") and "ما في" in await n.try_handle(B, "احذف ملاحظة 2")
    assert "اجتماع" in await n.try_handle(B, "ملاحظاتي")  # B untouched
    assert await n.try_handle(A, "كيفك اليوم؟") is None and await n.try_handle(A, "الملاحظة اللي قلتلك") is None




async def test_notes_clear_needs_confirmation():
    t = [1000.0]
    n = NotesSkill(NotesStore(), clock=lambda: t[0])
    await n.try_handle(A, "سجل ملاحظة: x")
    await n.try_handle(B, "سجل ملاحظة: y")
    assert "أكد" in await n.try_handle(A, "امسح كل ملاحظاتي")
    assert n.store.list(A)  # nothing deleted yet
    assert "حذفت كل" in await n.try_handle(A, "أكد حذف ملاحظاتي")
    assert n.store.list(A) == [] and n.store.list(B) != []
    await n.try_handle(A, "سجل ملاحظة: z")
    await n.try_handle(A, "امسح كل ملاحظاتي")
    t[0] += 500
    assert "ما في طلب" in await n.try_handle(A, "أكد حذف ملاحظاتي") and n.store.list(A)


