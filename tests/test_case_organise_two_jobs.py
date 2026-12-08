"""`case organise history clean` of a file two jobs of one case wrote at once.

CS4SG3U5P0 (2026-12-04): two main jobs started together; the file holds
5651 5651 ... 5661 5661 5662 5663 5662 5664 5665 ... -- the second job was
cancelled after 5662 (docs/architecture/double_job_history.md).
"""

from src.commands.case.organise_impl.history import check_file, unmix

from test_case_organise_history import HEADER, archive, names, run, values

TWO_JOBS = ([(t, 1.0) for t in (5651,)] + [(5651, 2.0)]
            + [x for t in range(5652, 5662) for x in ((t, 1.0), (t, 2.0))]
            + [(5662, 1.0), (5663, 1.0), (5662, 2.0)]
            + [(t, 1.0) for t in range(5664, 5671)])


def file_of(blocks, header_again_after=None):
    """`header_again_after`: the index of the block after which the second job's
    header is written (it opened the file after the first job's first block)."""
    out = HEADER
    for i, (t, v) in enumerate(blocks):
        out += f"tsId {t}\ntime {t * 0.05}\nothId 0\naleDisp 3 1\n{v} {t} 0.0\n"
        if i == header_again_after:
            out += HEADER
    return out


def test_unmix_keeps_one_block_per_step_of_the_stream_that_runs_furthest():
    ts = [t for t, _ in TWO_JOBS]
    keep, dropped = unmix(ts)
    assert [ts[i] for i in keep] == list(range(5651, 5671))
    assert len(dropped) == len(ts) - 20
    # the lagging stream's last block (the second 5662) is among the dropped
    assert 5662 in [ts[i] for i in dropped]


def test_a_file_one_job_wrote_is_returned_whole():
    keep, dropped = unmix(list(range(10, 100, 10)))
    assert keep == list(range(9)) and dropped == []


def test_a_restart_far_back_is_not_taken_for_a_second_job():
    ts = list(range(1, 200)) + list(range(50, 120))
    keep, dropped = unmix(ts)
    assert keep == list(range(len(ts))) and dropped == []


def test_a_job_that_started_later_keeps_the_steps_only_it_wrote():
    # A: 100..200; B (a second writer) starts again at 190 and runs on to 300
    ts = list(range(100, 201)) + list(range(190, 301))
    keep, dropped = unmix(ts)
    assert [ts[i] for i in keep] == list(range(100, 301))


def test_check_file_counts_the_mixed_blocks_and_no_restart(tmp_path):
    path = tmp_path / 'riser6.othd'
    path.write_text(file_of(TWO_JOBS))
    check = check_file(path)
    assert check['problems'] == [] and check['restarts'] == 0
    assert check['mixed'] == len(TWO_JOBS) - 20


def test_clean_writes_one_block_per_step_and_names_what_it_left_out(tmp_path):
    archive(tmp_path, {'riser6.othd': file_of(TWO_JOBS)})
    organizer, out = run(tmp_path, clean=True)
    cleaned = tmp_path / 'othd_files' / 'cleaned'
    assert names(cleaned) == ['riser6.othd']
    got = values(cleaned / 'riser6.othd')
    assert sorted(got) == list(range(5651, 5671))           # no step lost, none twice
    assert (cleaned / 'riser6.othd').read_text().count('tsId ') == 20
    assert '12 block(s)' in out and 'two jobs wrote it at once' in out
    assert 'tsId 5,651 – 5,662' in out


def test_verify_says_the_archive_has_a_second_writer(tmp_path):
    archive(tmp_path, {'riser6.othd': file_of(TWO_JOBS)})
    _, out = run(tmp_path, verify=True)
    assert 'second job writing at once' in out


def test_the_header_a_second_job_writes_again_is_not_part_of_a_block(tmp_path):
    """CS4SG3U5P0: `tsId 5651` was "an unusual layout": the second job's header
    (mask / nOths) sat after the first job's block, 2 lines longer than the rest."""
    path = tmp_path / 'riser6.othd'
    path.write_text(file_of(TWO_JOBS, header_again_after=0))
    check = check_file(path)
    assert check['problems'] == [] and check['mixed'] == len(TWO_JOBS) - 20
    from src.commands.case.organise_impl.history import scan_blocks
    header, blocks = scan_blocks(path)
    data = path.read_bytes()
    assert header == HEADER.encode() and len(blocks) == len(TWO_JOBS)
    first = data[blocks[0][1]:blocks[0][2]]
    assert first.startswith(b'tsId 5651') and b'mask' not in first


def test_clean_of_the_file_with_the_second_header(tmp_path):
    archive(tmp_path, {'riser6.othd': file_of(TWO_JOBS, header_again_after=0)})
    _, out = run(tmp_path, clean=True)
    cleaned = (tmp_path / 'othd_files' / 'cleaned' / 'riser6.othd').read_text()
    assert sorted(values(tmp_path / 'othd_files' / 'cleaned' / 'riser6.othd')) == list(range(5651, 5671))
    assert cleaned.count('mask') == 1 and 'unusual layout' not in out


def test_different_headers_name_the_runs_and_the_line(tmp_path):
    old = "mask 400\nnOths 1\n"
    archive(tmp_path, {'riser1.oisd': old + "tsId 1\nx 1\n", 'riser2.oisd': old + "tsId 2\nx 1\n",
                       'riser3.oisd': HEADER + "tsId 3\nx 1\n", 'riser4.oisd': HEADER + "tsId 4\nx 1\n"},
            ext='oisd')
    organizer, out = run(tmp_path, clean=True)
    assert 'different headers' in out
    assert "runs 1-2: line 1 is 'mask 400', the newest has 'mask 455'" in out
    assert 'runs 3-4: the newest header' in out
    assert '`case organise history clean 3-4`' in out


def test_the_clean_command_is_not_offered_when_the_newest_group_has_a_gap():
    from src.commands.case.organise_impl.history import header_mismatch
    a, b = b"mask 1\n", b"mask 2\n"
    text = ' '.join(header_mismatch([(1, b), (2, a), (3, b)]))
    assert 'runs 2: line 1' in text and 'clean only' not in text
