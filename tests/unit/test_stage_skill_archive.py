from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
from zipfile import ZipFile

from scripts.stage_skill_archive import stage
from worker.skill_foundry import dry_run_plan
from worker.skill_sandbox import SkillSandboxRunner, SkillSandboxViolation


class ArchiveStageTests(TestCase):
    def make_archive(self, files):
        sandbox = TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        path = Path(sandbox.name) / 'sample.zip'
        with ZipFile(path, 'w') as z:
            for name, content in files:
                z.writestr(name, content)
        return path, sha256(path.read_bytes()).hexdigest()

    def test_draft_never_imports_prose_or_grants_authority(self):
        path, digest = self.make_archive([('sample/paint/SKILL.md', 'The sample body')])
        drafts = stage(path, 'samples', digest)
        assert drafts == stage(path, 'samples', digest)
        draft = drafts[0]
        self.assertEqual(draft['approval_status'], 'draft')
        manifest = draft['manifest']
        self.assertEqual(manifest['skill_id'], 'imported-samples-paint')
        self.assertEqual(manifest['allowed_tools'], [])
        self.assertEqual(manifest['provenance']['member_sha256'], sha256(b'The sample body').hexdigest())
        self.assertNotIn('The sample body', str(manifest))
        self.assertEqual(dry_run_plan(manifest, {}, [], adapter_ready=True)['steps'], [])
        gateway = Mock()
        with self.assertRaisesRegex(SkillSandboxViolation, 'not executable'):
            SkillSandboxRunner(gateway).execute_skill(tenant_id='a', manifest=manifest, inputs={}, approval_valid=True)
        gateway.execute.assert_not_called()

    def test_wrong_digest_is_refused(self):
        path, _ = self.make_archive([('sample/paint/SKILL.md', 'The sample body')])
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            stage(path, 'samples', '0'*64)

    def test_invalid_path_and_collision_are_refused(self):
        for paths in (('sample/../paint/SKILL.md',), ('sample/a/paint/SKILL.md', 'sample/b/paint/SKILL.md')):
            path, digest = self.make_archive([(p, 'The sample body') for p in paths])
            with self.assertRaises(ValueError):
                stage(path, 'samples', digest)

    def test_does_not_extract_adjacent_scripts(self):
        path, digest = self.make_archive([('sample/paint/SKILL.md', 'The sample body'), ('sample/paint/sibling.py', 'Value')])
        self.assertEqual(len(stage(path, 'samples', digest)), 1)
        self.assertEqual([entry.name for entry in path.parent.iterdir()], ['sample.zip'])
