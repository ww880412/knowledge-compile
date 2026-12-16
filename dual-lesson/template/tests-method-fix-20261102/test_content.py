"""Offline behavior regressions; all fixture mutations stay in disposable copies."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'xuexi-template'))
sys.path.insert(0, str(ROOT / 'verify'))
os.environ['XT'] = str(ROOT / 'xuexi-template')
import fidelity as f
from html_document import Document
from content_check import semantic_check, review_scope


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def sample(self, source='系统必须保留执行证据，供后续复核每次变更。',
               text='系统保存每次变更的执行证据，供后续审核使用。', **point_fields):
        self.source = self.folder / 'source.md'
        self.page = self.folder / 'lesson.html'
        self.cp = self.folder / 'coverage.json'
        self.source.write_text(source)
        self.page.write_text(f'<p id="e1" data-points="p1">{text}</p>')
        self.coverage = {'source_sha256': digest(self.source), 'points': [
            {'id': 'p1', 'blocks': ['b0001'], 'lines': [1, 1], 'kind': 'view',
             'summary': '', 'required': [], 'target': ['e1'], **point_fields}]}
        self.cp.write_text(json.dumps(self.coverage, ensure_ascii=False))
        return self.coverage

    def coverage_check(self):
        return f.check_coverage(self.source, self.page, self.coverage)

    def length(self, source, body, **coverage):
        return f.check_length(f.blocks(source), Document(body).root, coverage)


class Qualifiers(Fixture):
    def test_each_strong_qualifier_is_locked(self):
        self.sample('系统往往需要验证，而且必须保留证据。', '系统通常需要验证，而且还要保留执行证据。')
        errors, _ = self.coverage_check()
        self.assertTrue(any('P5-QUAL: p1' in x and '必须' in x for x in errors))
        self.assertFalse(any('往往组 原文' in x for x in errors))

    def test_groups(self):
        for original, actual in [('往往', '通常'), ('必须', '务必'), ('可能', '或许'), ('大约十次', '十次左右')]:
            with self.subTest(original=original):
                e, _ = f.check_qualifiers('系统'+original+'进行验证。', '系统'+actual+'进行验证。', {'id': 'p1'})
                self.assertEqual(e, [])

    def test_repeated_group_requires_each_occurrence(self):
        for source, text, missing in [
            ('系统必须记录输入，必须记录输出。', '系统必须记录输入，还会记录完整输出。', 1),
            ('系统必须记录输入，必须记录输出，必须保留报告。', '系统必须记录输入，还会记录输出和保留报告。', 2),
            ('系统往往先核查输入，一般还会保留报告。', '系统先核查输入，一般还会保留报告。', 1),
            ('系统往往先核查完整输入内容。', '系统一般先核查完整输入内容。', 0),
            ('系统往往先核查输入，一般还会保留报告。', '系统通常先核查输入，一般还会保留报告。', 0),
        ]:
            with self.subTest(source=source, text=text):
                self.sample(source, text)
                errors = [e for e in self.coverage_check()[0] if 'P5-QUAL:' in e]
                self.assertEqual(len(errors), int(missing > 0))
                if missing == 2:
                    self.assertTrue(any('记录输出' in e for e in errors))
                    self.assertTrue(any('保留报告' in e for e in errors))

    def test_omit_is_counted_and_requires_positive_integer(self):
        for entries, missing in [
            ([{'word': '必须', 'reason': '合并说明'}], 1),
            ([{'word': '必须', 'reason': '合并说明', 'count': 2}], 0),
            ([{'word': '必须', 'reason': '合并说明'}] * 2, 0),
            *[([{'word': '必须', 'reason': '合并说明', 'count': count}], 2)
              for count in [0, -1, True, '2', 1.5]],
            ([{'word': '必须', 'reason': '  ', 'count': 2}], 2),
        ]:
            with self.subTest(entries=entries):
                self.sample('系统必须记录输入，必须记录输出，必须保留报告。',
                            '系统必须记录输入，还会记录输出和保留报告。', qualifier_omit=entries)
                self.assertEqual(sum('P5-QUAL:' in e for e in self.coverage_check()[0]), int(missing > 0))

    def test_language_is_decided_for_whole_article(self):
        self.sample('系统必须保存记录。\n\n' + '这里说明证据管理和记录保存的工作过程。' * 8,
                    'record input output logs and traces for audit', required=['审计记录'])
        self.coverage['points'].append({'id': 'p2', 'blocks': ['b0002'], 'lines': [3, 3],
                                       'kind': 'view', 'summary': '', 'required': [], 'target': ['e2']})
        self.page.write_text(self.page.read_text() + '<p id="e2" data-points="p2">' +
                             '这里展开讲解证据管理与保存记录的过程。' * 8 + '</p>')
        errors, report = self.coverage_check()
        self.assertTrue(any('P5-QUAL: p1' in e for e in errors))
        self.assertTrue(any('P4-FRAG: p1' in r for r in report))
        self.assertFalse(any('跨语种' in r for r in report))

    def test_source_code_and_math_do_not_downgrade_qualifier_error(self):
        for fence in ['```python', '$$']:
            with self.subTest(fence=fence):
                self.sample()
                end = '```' if fence.startswith('```') else '$$'
                self.source.write_text(self.source.read_text() + '\n\n' + fence + '\n' +
                                       'record input output evidence audit logs\n' * 80 + end)
                self.coverage['source_sha256'] = digest(self.source)
                self.coverage['skip'] = [{'block': 'b0002', 'reason': '仅核对讲解'}]
                errors, report = self.coverage_check()
                self.assertTrue(any('P5-QUAL: p1' in e for e in errors))
                self.assertFalse(any('WARN P5-QUAL:' in r for r in report))

    def test_page_unmapped_text_does_not_downgrade_qualifier_error(self):
        english = 'record input output evidence audit logs ' * 80
        for extra in ['<pre><code>' + english + '</code></pre>',
                      '<script type="application/json">' + json.dumps({'question': english}) + '</script>',
                      '<nav>' + english + '</nav>']:
            with self.subTest(extra=extra[:30]):
                self.sample()
                self.page.write_text(self.page.read_text() + extra)
                errors, report = self.coverage_check()
                self.assertTrue(any('P5-QUAL: p1' in e for e in errors))
                self.assertFalse(any('WARN P5-QUAL:' in r for r in report))

    def test_group_report_lists_all_positions_and_counts(self):
        errors, _ = f.check_qualifiers('通常需要保存输入，往往还需保存输出。',
                                       '常常需要保存输入，还需保存输出。', {'id': 'p1'})
        self.assertEqual(len(errors), 1)
        self.assertIn('往往组 原文 2 处', errors[0])
        self.assertIn('位置 1：', errors[0])
        self.assertIn('位置 10：', errors[0])
        self.assertIn('讲解只有 1 处', errors[0])

    def test_group_omit_accepts_any_equivalent_word(self):
        for word in ['通常', '往往', '一般', '常要']:
            with self.subTest(word=word):
                errors, _ = f.check_qualifiers('通常需要保存输入，往往还需保存输出。',
                    '系统保存输入和输出。', {'id': 'p1', 'qualifier_omit': [
                        {'word': word, 'reason': '合并说明', 'count': 2}]})
                self.assertEqual(errors, [])
                errors, _ = f.check_qualifiers('通常需要保存输入，往往还需保存输出。',
                    '系统保存输入和输出。', {'id': 'p1', 'qualifier_omit': [
                        {'word': word, 'reason': '合并说明'}]})
                self.assertEqual(len(errors), 1)

    def test_expanded_groups_without_bare_zhi_or_yao(self):
        for word in ['经常', '时常', '常会', '常要']:
            self.assertEqual(f.check_qualifiers('系统往往保存记录。', '系统' + word + '保存记录。', {'id': 'p1'})[0], [])
        self.assertEqual(f.check_qualifiers('系统看似运行正常。', '系统看起来运行正常。', {'id': 'p1'})[0], [])
        for original, text in [('系统仅保存记录。', '系统只保存记录。'), ('系统必须保存记录。', '系统要保存记录。')]:
            self.assertTrue(f.check_qualifiers(original, text, {'id': 'p1'})[0])

    def test_collapsed_qualifiers_do_not_count(self):
        self.sample(text='系统保存执行证据供后续审核使用。')
        for body in [
            '<div class="callout" id="e1" data-points="p1">系统保存执行证据供后续审核使用。<details><summary>详情</summary>必须保留证据。</details></div>',
            '<details><summary>详情</summary><p id="e1" data-points="p1">系统必须保存执行证据供后续审核使用。</p></details>',
        ]:
            with self.subTest(body=body):
                self.page.write_text(body)
                self.assertTrue(any('P5-QUAL:' in e for e in self.coverage_check()[0]))

    def test_omit_requires_nonempty_reason(self):
        for reason in ['', '  ', None, '此要点只解释术语，限定由另一要点承接']:
            with self.subTest(reason=reason):
                self.sample(qualifier_omit=[{'word': '必须', 'reason': reason}])
                errors, _ = self.coverage_check()
                self.assertEqual(any('P5-QUAL:' in x for x in errors), not bool(reason and reason.strip()))

    def test_weak_words_and_nonqualifying_yue(self):
        for source in ['以下几点介绍系统如何运行。', '如下介绍系统如何运行。', '我们预约 3 次并节约 30%，约束没有改变。']:
            e, r = f.check_qualifiers(source, '系统的执行过程在此展开说明。', {'id': 'p1'})
            self.assertEqual((e, r), ([], []))
        e, r = f.check_qualifiers('系统有时需要重试。', '系统会执行重试。', {'id': 'p1'})
        self.assertEqual(e, [])
        self.assertTrue(any('WARN P5-' in x for x in r))

    def test_cross_language_one_warning_per_point(self):
        e, r = f.check_qualifiers('Usually a model must only run roughly once; it may fail.', '模型执行一次运行，也会出现失败的结果。', {'id': 'p1'}, same_language=False)
        self.assertEqual(e, [])
        self.assertEqual(len(r), 1)
        for word in ['usually', 'must', 'only', 'roughly', 'may']:
            self.assertIn(word, r[0])
        self.assertEqual(f.check_qualifiers('Talk about models.', '这里介绍模型的工作原理。', {'id': 'p1'}, same_language=False), ([], []))

    def test_hidden_or_other_point_cannot_supply_qualifier(self):
        self.sample(text='系统保存执行证据供后续审核使用。<span hidden>必须</span>')
        self.page.write_text(self.page.read_text() + '<p>必须保留证据。</p>')
        self.assertTrue(any('P5-QUAL:' in x for x in self.coverage_check()[0]))

    def test_negated_necessity_is_not_equivalent(self):
        errors, _ = f.check_qualifiers('系统必须记录证据。', '系统不必须记录证据。', {'id': 'p1'})
        self.assertTrue(errors)

    def test_omit_does_not_relax_existing_comparison_error(self):
        self.sample('系统不超过 1 次验证就会结束。', '系统不到 1 次验证就会结束并保存记录。',
                    qualifier_omit=[{'word': '不超过', 'reason': '测试不能绕过比较边界'}])
        self.assertTrue(any('P6-COMPARE:' in x for x in self.coverage_check()[0]))


class CopyAndRequired(Fixture):
    def test_scoped_copy_exemption_and_report(self):
        source = '系统往往只是记录执行证据持久化结果。'
        self.sample(source, source, required=['执行证据持久化'])
        root = Document(self.page.read_text()).root
        expected = f.blocks(source)
        page = f.norm(f.public_text(root, keep_hidden=True))
        positions = f.copy_exempt_positions(root, expected, self.coverage)
        for phrase in ['往往只是', '执行证据持久化']:
            start = page.index(phrase)
            self.assertTrue(set(range(start, start+len(phrase))) <= positions)
        _, report = f.check(source, self.page.read_text(), coverage=self.coverage)
        self.assertIn('往往只是', next(x for x in report if x.startswith('照抄豁免子串')))
        # Identical text in an unmapped paragraph must not receive point exemptions.
        self.page.write_text(self.page.read_text() + '<p>'+source+'</p>')
        root = Document(self.page.read_text()).root
        positions = f.copy_exempt_positions(root, expected, self.coverage)
        second = len(f.norm(source)) + source.index('往往')
        self.assertNotIn(second, positions)

    def test_copy_limit_and_continuous_limit_remain(self):
        source = '系统必须保留执行证据以便核查错误来源。' * 5
        self.sample(source, source, required=[source])
        errors, _ = f.check(source, self.page.read_text(), coverage=self.coverage)
        self.assertTrue(any('连续照抄' in x for x in errors))

    def test_long_required_cannot_bypass_cumulative_copy_limit(self):
        sentences = [
            '输入记录包含完整的请求内容和执行环境信息，审核人员据此追查故障发生时的具体操作过程。',
            '输出报告保存各个阶段的处理结果与异常情况，维护人员据此还原任务结束以前的状态变化。',
            '变更档案记录不同版本之间的参数差异和调整原因，开发人员据此判断修改带来的实际影响。',
        ]
        self.sample('\n\n'.join(sentences))
        self.coverage['points'][0].update(blocks=['b0001', 'b0002', 'b0003'], lines=[1, 5], required=sentences)
        body = '<div data-points="p1">' + '换个角度解释。'.join(sentences) + '</div>'
        errors, _ = f.check(self.source.read_text(), body, coverage=self.coverage)
        self.assertTrue(any('原文匹配总量' in e for e in errors))
        self.assertFalse(any('连续照抄' in e for e in errors))

    def test_required_exemption_length_boundaries(self):
        for term, exempt in [('执行证据持久化层', True), ('执行证据持久化层级', False),
                             ('record input data', True), ('record all input data', False)]:
            with self.subTest(term=term):
                self.sample(term, term, required=[term])
                root = Document(self.page.read_text()).root
                positions = f.copy_exempt_positions(root, f.blocks(term), self.coverage)
                self.assertEqual(positions, set(range(len(f.norm(term)))) if exempt else set())

    def test_public_quote_budget_ignores_new_exemptions(self):
        for source in ['执行证据持久化', '系统往往只是记录执行证据持久化结果。']:
            self.sample(source, source, required=[source])
            root = Document('<blockquote><p data-points="p1">'+source+'</p><cite>原文</cite></blockquote>').root
            errors = f.public_quotes(root, source, f.blocks(source))
            self.assertTrue(any('公开引用总量' in e for e in errors))
        source = 'TensorFlow'
        root = Document('<q>TensorFlow<cite>原文</cite></q>').root
        self.assertEqual(f.public_quotes(root, source, f.blocks(source)), [])

    def test_empty_required_reason(self):
        for reason in ['', ' ', '这里的名称只是导航，与本要点无关']:
            self.sample('TensorFlow 用于执行模型训练任务。', '这个系统负责执行模型训练和调试任务。', required_none_reason=reason)
            errors, _ = self.coverage_check()
            self.assertEqual(any('P4-EMPTY:' in x for x in errors), not bool(reason.strip()))

    def test_bold_candidate_also_requires_confirmation(self):
        self.sample('**保留完整证据**，供以后核查。')
        self.assertTrue(any('P4-EMPTY:' in x for x in self.coverage_check()[0]))

    def test_fragments(self):
        for source, term in [('TensorFlow drives training.', 'ensor'), ('系统记录验证证据。', '证'), ('系统记录验证证据。', '审查记录')]:
            with self.subTest(term=term):
                self.sample(source, '系统记录验证证据以供后续审查和复核。', required=[term])
                _, report = self.coverage_check()
                self.assertTrue(any('P4-FRAG:' in x for x in report))
        self.sample('TensorFlow drives training.', 'TensorFlow 负责执行模型训练和验证。', required=['TensorFlow'])
        self.assertFalse(any('P4-FRAG:' in x for x in self.coverage_check()[1]))

    def test_translated_required_still_locks_missing_step(self):
        self.sample('Normalize all scores to the same scale.', '每个验证器得到权重以后，直接过滤质量差的验证器。', required=['同一尺度'])
        e, r = self.coverage_check()
        self.assertTrue(any('P4:' in x and '同一尺度' in x for x in e))
        self.assertFalse(any('P4-FRAG:' in x for x in r))

    def test_term_noise_and_grouping(self):
        raw = 'The And So But Models INAUDIBLE CROSSTALK LAUGHTER MUSIC model-- is-- SymPy Pareto MATH500'
        self.assertEqual(f.terms_in(raw), {'SymPy', 'Pareto', 'MATH500'})
        self.sample(raw, '这是对相关数学工具和评测数据集的介绍。')
        terms = [x for x in self.coverage_check()[1] if 'P4-TERM:' in x]
        self.assertEqual(len(terms), 1)
        for term in ['SymPy', 'Pareto', 'MATH500']:
            self.assertIn(term, terms[0])


class ConflictsAndReview(Fixture):
    def test_source_conflict_attribution(self):
        for text, expected in [('口述：系统以正确答案为依据进行下一次采样。', True),
                               ('论文指出：系统以正确答案为依据进行下一次采样。', True),
                               ('论文背景先在这里介绍。口述：系统以正确答案为依据进行下一次采样。', True),
                               ('论文 Weaver 指出：系统以正确答案为依据进行下一次采样。', False),
                               ('Weaver 指出：系统以正确答案为依据进行下一次采样。', False),
                               ('论文指出：系统以正确答案为依据。<span hidden>Weaver</span>', True),
                               ('口述：系统以正确答案为依据。<span hidden>论文</span>', True)]:
            self.sample('Source describes the wrong steps and a correct answer.', text)
            self.coverage['source_conflicts'] = [{'point': 'p1', 'transcript': '答案正确但过程错', 'other': '答案错误的采样', 'basis': 'Weaver §3 / https://example.test'}]
            for basis in ['Weaver §3 / https://example.test', '论文 Weaver §3 / https://example.test']:
                with self.subTest(text=text, basis=basis):
                    self.coverage['source_conflicts'][0]['basis'] = basis
                    self.assertEqual(any('P6-CONFLICT:' in x for x in self.coverage_check()[0]), expected)

    def review(self, kind='讲浅', severity='major', **fields):
        self.sample('系统收集证据，再验证输出。', '系统收集证据，再验证输出，并保留报告。')
        record = {'status': 'completed', 'source_sha256': digest(self.source), 'coverage_sha256': digest(self.cp), 'page_sha256': digest(self.page),
                  'reviewer': 'test fixture only', 'date': '2026-11-02', 'scope': {**review_scope(self.source.read_text(), self.coverage), 'page_reviewed': True},
                  'issues': [{'id': 'I1', 'block': 'b0001', 'source_quote': '系统收集证据', 'page_quote': '系统收集证据', 'target': 'e1',
                              'type': kind, 'severity': severity, 'status': 'open', 'reason': '测试门槛，不是真实评审', **fields}]}
        path = self.folder / 'review.json'; path.write_text(json.dumps(record, ensure_ascii=False))
        return semantic_check(path, self.source, self.cp, self.page, self.coverage)

    def test_semantic_severity_matrix(self):
        for kind in ['歪曲', '缺失', '泛化', '讲浅', '添加']:
            for severity in ['minor', 'major', 'critical']:
                with self.subTest(kind=kind, severity=severity):
                    errors, report = self.review(kind, severity)
                    blocking = kind in {'歪曲', '缺失'} or severity != 'minor'
                    self.assertEqual(any('SEMANTIC-OPEN: I1' in x for x in errors), blocking)
                    self.assertEqual(any('WARN SEMANTIC-OPEN: I1' in x for x in report), not blocking)

    def test_author_cannot_close_reviewers_open_issue(self):
        errors, _ = self.review('缺失', 'minor', status='closed', reviewer_status='open', resolution='作者关闭')
        self.assertTrue(any('SEMANTIC-OPEN: I1' in x for x in errors))

    def test_reviewer_status_must_be_closed(self):
        for status in ['open', 'reopened', 'pending', '', None, 'closed']:
            with self.subTest(status=status):
                errors, _ = self.review('缺失', 'minor', status='closed', reviewer_status=status, resolution='作者关闭')
                self.assertEqual(any('SEMANTIC-OPEN: I1' in e for e in errors), status != 'closed')
        errors, _ = self.review('缺失', 'minor', status='closed', resolution='已关闭的旧记录')
        self.assertEqual(errors, [])

    def test_closed_issue_still_needs_resolution(self):
        errors, _ = self.review(status='closed', reviewer_status='open')
        self.assertTrue(any('关闭问题缺 resolution' in x for x in errors))

    def test_review_stays_optional(self):
        self.sample()
        errors, report = semantic_check(None, self.source, self.cp, self.page, self.coverage)
        self.assertEqual(errors, [])
        self.assertIn('SEMANTIC-NONE', report[0])

    def test_new_decisions_enter_review_scope(self):
        self.sample(qualifier_omit=[{'word': '必须', 'reason': '移到另一要点'}], required_none_reason='没有专名')
        self.coverage.update(length_reason='补充故障示例', source_conflicts=[{'point': 'p1', 'transcript': 'a', 'other': 'b', 'basis': '论文'}])
        scope = review_scope(self.source.read_text(), self.coverage)
        self.assertTrue({'qualifier:p1:必须', 'required-none:p1', 'length'} <= set(scope['omits_reviewed']))
        self.assertIn('conflict:1', scope['forms_reviewed'])


class Length(Fixture):
    def test_public_text_includes_quiz_and_sim(self):
        body = '<p data-points="p1">讲解文字</p><div class="quiz"><script type="application/json">[{"q":"为什么重试？","opts":["状态过期","网络中断"],"a":0,"why":"状态需要更新。"}]</script></div><div data-sim=\'{"steps":[{"say":"更新后再次执行"}]}\'></div>'
        root = Document(body).root
        for phrase in ['为什么重试', '网络中断', '状态需要更新', '更新后再次执行']:
            self.assertIn(phrase, f.public_text(root))
            self.assertIn(phrase, f.length_parts(root)[0]['aux'])

    def test_partition_no_double_count_and_no_headings(self):
        body = '<h1>标题不算</h1><p data-points="p1">甲<b>乙</b>丙</p><div class="extra"><p data-points="p1">丁戊</p></div><nav>己庚</nav><p hidden>不可见</p><p class="src">出处不算</p>'
        parts, _ = f.length_parts(Document(body).root)
        self.assertEqual(parts, {'core': '甲乙丙', 'extra': '丁戊', 'aux': '己庚'})

    def test_source_styled_extra_is_still_supplement(self):
        parts, _ = f.length_parts(Document('<p class="src extra">教学补充</p><p class="src">原文出处</p>').root)
        self.assertEqual(parts['extra'], '教学补充')

    def test_merge_blocks_keeps_each_qualifier(self):
        self.sample('系统通常需要验证。\n\n系统必须保存记录。', '系统往往需要验证，并且还要保存全部记录以供回查。')
        self.coverage['points'][0].update(blocks=['b0001', 'b0002'], lines=[1, 3])
        self.coverage['mode'] = 'guide'
        errors, _ = self.coverage_check()
        self.assertTrue(any('P5-QUAL: p1' in x and '必须' in x for x in errors))
        self.assertFalse(any('往往组 原文' in x for x in errors))

    def test_extra_thresholds_and_reason(self):
        for core, extra in [(100, 16), (6000, 801)]:
            for reason in ['', '   ', '增加具体操作示例供理解机制']:
                errors, _ = self.length('源'*10000, '<p data-points="p1">'+'讲'*core+'</p><p class="extra">'+'补'*extra+'</p>', length_reason=reason)
                self.assertEqual(any('LENGTH-EXTRA' in x for x in errors), not bool(reason.strip()))
        errors, _ = self.length('源'*1000, '<p data-points="p1">'+'讲'*100+'</p><p>'+'补'*15+'</p>')
        self.assertFalse(any('LENGTH-EXTRA' in x for x in errors))

    def test_guide_default_and_full(self):
        for settings, warn in [({}, True), ({'mode': 'full'}, False), ({'length_reason': '需保留推导'}, False)]:
            errors, report = self.length('原'*100, '<p data-points="p1">'+'讲'*61+'</p>', **settings)
            self.assertFalse(errors)
            self.assertEqual(any(x.startswith('WARN LENGTH-GUIDE') for x in report), warn)

    def test_expand_requires_both_conditions_and_shows_sections(self):
        for count, blocked in [(1500, False), (2000, False), (2001, True)]:
            body = '<section class="sec" id="chapter"><p data-points="p1">'+'讲'*count+'</p></section>'
            errors, _ = self.length('源'*1000, body, mode='full')
            self.assertEqual(any('LENGTH-EXPAND' in x for x in errors), blocked)
            if blocked:
                self.assertTrue(any('chapter' in x for x in errors))
                self.assertEqual(self.length('源'*1000, body, length_reason='补充例子和推导')[0], [])

    def test_cross_language_no_ratio_error_and_course_no_default_guide(self):
        errors, report = self.length('A short source.', '<p data-points="p1">'+'讲解'*1500+'</p>')
        self.assertEqual(errors, [])
        self.assertTrue(any('WARN LENGTH:' in x for x in report))
        _, report = self.length('[00:01] '+'原'*100, '<p data-points="p1">'+'讲'*90+'</p>')
        self.assertFalse(any('LENGTH-GUIDE' in x for x in report))

    def test_close_reading_has_no_guide_limit(self):
        errors, report = f.check('原文', '<!-- mode: close-reading -->\n<p>讲解</p>', coverage={'mode': 'guide'})
        self.assertFalse(any('LENGTH' in x for x in errors+report))

    def test_guide_does_not_disable_required_qualifiers_or_numbers(self):
        self.sample('系统必须保留 3 次验证证据。', '系统保留执行结果，以供后续查询和检查。', required=['验证证据'])
        self.coverage['mode'] = 'guide'
        self.coverage['numbers'] = [{'id': 'n0001', 'block': 'b0001', 'value': '3', 'unit': '次', 'point': 'p1'}]
        errors, _ = self.coverage_check()
        for code in ['P4:', 'P5-QUAL:', 'P3: 缺数字']:
            self.assertTrue(any(code in x for x in errors))


class RealSamples(Fixture):
    def load_sample(self, name):
        folder = self.folder / name
        shutil.copytree(ROOT / 'samples' / name, folder, symlinks=True)
        self.source = folder / 'source/source.md'; self.page = folder / 'lesson/lesson.html'; self.cp = folder / 'lesson/coverage.json'
        self.coverage = json.loads(self.cp.read_text())
        return folder

    def test_holon_current_and_historical_qualifier_losses(self):
        folder = self.load_sample('holon')
        errors, _ = self.coverage_check()
        self.assertTrue(any('P5-QUAL: p0018' in x and '必须' in x for x in errors))
        record = json.loads((folder / 'lesson/semantic-review.json').read_text())
        by_id = {i['id']: i for i in record['issues']}
        # The supplied sample already fixes I07/I19; reproduce old wording in a copy.
        body = self.page.read_text()
        for ident, word in [('I07', '不敢轻易'), ('I19', '往往')]:
            issue = by_id[ident]
            point = next(p for p in self.coverage['points'] if issue['block'] in p['blocks'])
            self.assertFalse(any(f'P5-QUAL: {point["id"]} {word}组 原文' in x for x in errors))
            # Replace only this element's body, preserving its mapping and target.
            import re
            changed = re.sub(r'(<(?:p|li)\b[^>]*\bid="'+issue['target']+r'"[^>]*>).*?(</(?:p|li)>)', lambda m: m[1]+issue['page_quote']+m[2], body, flags=re.S)
            self.assertNotEqual(changed, body)
            self.page.write_text(changed)
            failures, _ = self.coverage_check()
            self.assertTrue(any(f'P5-QUAL: {point["id"]}' in x and word in x for x in failures), failures)
        self.page.write_text(body)

    def test_holon_additions_and_reviewer_open(self):
        folder = self.load_sample('holon')
        errors, report = semantic_check(folder/'lesson/semantic-review.json', self.source, self.cp, self.page, self.coverage)
        for ident in ['I09', 'I10', 'I14', 'I18', 'I20']:
            self.assertTrue(any(f'WARN SEMANTIC-OPEN: {ident} 添加' in x for x in report))
        self.assertTrue(any('SEMANTIC-OPEN: I23' in x for x in errors))
        self.assertTrue(any('SEMANTIC-STALE' in x for x in errors))  # Never rebind old review hashes.

    def test_l03_empty_required_term_noise_and_missing_normalization(self):
        self.load_sample('cs329a-L03')
        errors, report = self.coverage_check()
        self.assertTrue(any('P4-EMPTY:' in x for x in errors))
        terms = [x for x in report if 'P4-TERM:' in x]
        self.assertLess(len(terms), 80)
        for point, term in [('p0054', 'SymPy'), ('p0019', 'Pareto'), ('p0051', 'MATH500')]:
            self.assertTrue(any(point in x and term in x for x in terms))
        block = next(b for b in f.blocks(self.source.read_text()) if b['line'] <= 133 <= b['end_line'])
        self.assertIn('same scale', block['raw'])
        point = next(p for p in self.coverage['points'] if block['id'] in p['blocks'])
        point['required'] = ['同一尺度']
        errors, _ = self.coverage_check()
        self.assertTrue(any('P4: '+point['id']+' 讲解可见正文缺必保项 同一尺度' in x for x in errors))


if __name__ == '__main__':
    unittest.main()
