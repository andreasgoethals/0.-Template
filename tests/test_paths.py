# Tests for the template's default resolver; adapt them if the project changes storage policy.
# Exercise durable/execution separation and experiment isolation without a cluster.
"""`src/utils/paths.py` — the resolver. Tested because every other module trusts it.

The interesting cases are the ones that only happen on the cluster, so they are forced with
environment variables rather than left untested until a job hits them.
"""

from __future__ import annotations

import pytest

from src.utils import paths


def test_repo_root_is_the_repository() -> None:
    """Resolved from `__file__`, so it is the same from any working directory."""
    assert (paths.REPO_ROOT / "pyproject.toml").is_file()
    assert (paths.REPO_ROOT / "src" / "utils" / "paths.py").is_file()


def test_off_cluster_everything_collapses_into_the_repo(monkeypatch) -> None:
    """No cluster, no overrides: one tree, inside the repository."""
    for var in ("VSC_DATA", "VSC_SCRATCH", "VSC_PROJECT_LUSTRE1", *paths.STAGING_ENV_VARS):
        monkeypatch.delenv(var, raising=False)
    assert paths.on_vsc() is False
    assert paths.outputs_dir() == paths.REPO_ROOT / "output"
    # results/ is a plain subdirectory locally; the tier split is invisible off-cluster.
    assert paths.results_dir() == paths.REPO_ROOT / "output" / "results"
    assert paths.checkpoints_dir() == paths.REPO_ROOT / "checkpoints"


@pytest.mark.parametrize("with_data", [False, True])
def test_sofia_refuses_local_and_leuven_storage(tmp_path, monkeypatch, with_data):
    monkeypatch.setenv("SLURM_CLUSTER_NAME", "Sofia")
    if with_data:
        monkeypatch.setenv("VSC_DATA", str(tmp_path / "data"))
        monkeypatch.setenv("VSC_PROJECT_ROOT", str(tmp_path / "project"))
    for resolve in (paths.data_root, paths.raw_dir, paths.results_dir, paths.logs_dir):
        with pytest.raises(ValueError, match="Sofia"):
            resolve()
    assert not list(tmp_path.iterdir())


def test_leuven_output_splits_across_data_and_project(tmp_path, monkeypatch) -> None:
    """Keep retained results on Leuven PROJECT and compact reports on Leuven DATA."""
    monkeypatch.setenv("SLURM_CLUSTER_NAME", "wice")
    monkeypatch.setenv("VSC_DATA", str(tmp_path / "data"))
    monkeypatch.setenv(paths.STAGING_ENV_VARS[0], str(tmp_path / "staging"))

    assert paths.on_vsc() is True
    assert paths.outputs_dir() == tmp_path / "data" / paths.PROJECT_NAME / "output"
    assert paths.results_dir() == tmp_path / "staging" / paths.PROJECT_NAME / "output" / "results"
    # Everything else under output/ stays on $VSC_DATA — few inodes on staging.
    assert paths.logs_dir().is_relative_to(tmp_path / "data")
    assert paths.figures_dir().is_relative_to(tmp_path / "data")
    assert paths.manifests_dir().is_relative_to(tmp_path / "data")


def test_project_name_is_inserted_only_on_shared_tiers(tmp_path, monkeypatch) -> None:
    """A shared tier needs a `<Project>/` component; the repo root already IS the project. Without
    this the cluster path would be `<Project>/<Project>/output`."""
    monkeypatch.setenv("VSC_DATA", str(tmp_path))
    assert paths.outputs_dir() == tmp_path / paths.PROJECT_NAME / "output"

    monkeypatch.delenv("VSC_DATA")
    monkeypatch.delenv(paths.STAGING_ENV_VARS[0], raising=False)
    assert paths.outputs_dir() == paths.REPO_ROOT / "output"


def test_staging_override_works_off_cluster(tmp_path, monkeypatch) -> None:
    """The override has to work on a laptop — that is where it is used, to keep big files
    off the repository disk, and it is how these tests reach the staging branch at all."""
    monkeypatch.delenv("VSC_DATA", raising=False)
    monkeypatch.setenv(paths.STAGING_ENV_VARS[0], str(tmp_path / "external"))
    assert paths.on_vsc() is False
    assert paths.checkpoints_dir().is_relative_to(tmp_path / "external")


def test_cluster_allocation_must_be_configured(monkeypatch, tmp_path):
    monkeypatch.setenv("VSC_DATA", str(tmp_path))
    for name in paths.STAGING_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValueError, match="allocated"):
        paths.staging_root()


def test_relative_override_uses_repo_not_cwd(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.STAGING_ENV_VARS[0], "storage")
    monkeypatch.chdir(tmp_path)
    assert paths.staging_root() == paths.REPO_ROOT / "storage"


@pytest.mark.parametrize(
    "name",
    [
        "../escape",
        "analysis/../report",
        r"nested\name",
        "/absolute",
        "C:/absolute",
        "analysis//report",
        "analysis/./report",
        "",
        ".",
        "..",
    ],
)
def test_figure_folder_cannot_escape(name):
    with pytest.raises(ValueError):
        paths.figures_dir(name)


def test_new_report_parent_can_appear_during_validation(tmp_path, monkeypatch):
    root = tmp_path / "output"
    monkeypatch.setattr(paths, "outputs_dir", lambda: root)
    original = type(root).lstat

    def competing_create(path, *args, **kwargs):
        try:
            return original(path, *args, **kwargs)
        except FileNotFoundError:
            if path == root:
                root.mkdir()
            raise

    monkeypatch.setattr(type(root), "lstat", competing_create)
    assert paths.figures_dir("analysis/report") == root / "analysis/figures/report"
    assert root.is_dir()


def test_figures_dir_is_per_notebook() -> None:
    root = paths.figures_dir()
    assert paths.figures_dir("some_notebook") == root / "some_notebook"
    assert paths.captions_path() == paths.outputs_dir() / "CAPTIONS.md"
    assert paths.all_results_path() == paths.outputs_dir() / "All_Results.md"


def test_config_path_appends_the_suffix_once() -> None:
    assert paths.config_path("example").name == "example.yaml"
    assert paths.config_path("example.yaml").name == "example.yaml"


@pytest.mark.parametrize("experiment", ["experiment1", "analysis/group"])
@pytest.mark.parametrize("cluster", [False, True])
def test_experiment_layout_on_both_tiers(tmp_path, monkeypatch, experiment, cluster):
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path / "repo")
    monkeypatch.delenv("VSC_DATA", raising=False)
    for name in paths.STAGING_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    personal = staged = tmp_path / "repo" / "output"
    if cluster:
        monkeypatch.setenv("VSC_DATA", str(tmp_path / "data"))
        monkeypatch.setenv(paths.STAGING_ENV_VARS[0], str(tmp_path / "project"))
        personal = tmp_path / "data" / paths.PROJECT_NAME / "output"
        staged = tmp_path / "project" / paths.PROJECT_NAME / "output"
    assert paths.outputs_dir(experiment) == personal / experiment
    assert paths.logs_dir(experiment) == personal / experiment / "logs"
    assert paths.manifests_dir(experiment) == personal / experiment / "manifests"
    assert paths.results_dir("scores.csv", experiment=experiment) == (
        staged / experiment / "results" / "scores.csv"
    )
    assert paths.figures_dir(f"{experiment}/report") == personal / experiment / "figures/report"
    assert paths.config_path(f"{experiment}/smoke") == (
        paths.REPO_ROOT / "config" / experiment / "smoke.yaml"
    )


def test_data_search_paths_look_in_the_repo_first(tmp_path, monkeypatch) -> None:
    """Repo first so a laptop with the data checked out needs no configuration; staging
    second so the same code finds it on the cluster."""
    monkeypatch.setenv(paths.STAGING_ENV_VARS[0], str(tmp_path / "staging"))
    roots = paths.data_search_paths("raw")
    assert roots[0] == paths.REPO_ROOT / "data" / "raw"
    assert len(roots) == 2


def test_resolve_writable_probes_with_a_real_write(tmp_path) -> None:
    """`mkdir(exist_ok=True)` is not enough: a directory can exist and be unwritable."""
    good = tmp_path / "writable"
    assert paths.resolve_writable(good) == good
    assert not (good / ".write_probe").exists()  # the probe cleans up after itself


def test_unwritable_destination_fails_without_creating_fallback(tmp_path) -> None:
    """A failed destination must not redirect a large write into DATA."""
    blocked = tmp_path / "file_not_a_dir"
    blocked.write_text("in the way", encoding="utf-8")
    with pytest.raises(OSError):
        paths.resolve_writable(blocked)
    assert not (tmp_path / "fallback").exists()


def test_ensure_creates_the_parent_for_a_file_path(tmp_path) -> None:
    target = paths.ensure(tmp_path / "a" / "b" / "thing.csv")
    assert target.parent.is_dir() and not target.exists()
    assert paths.ensure(tmp_path / "c" / "d").is_dir()


def test_describe_reports_every_root() -> None:
    """Logged at job start, so a run records where it actually wrote."""
    info = paths.describe()
    for key in ("project", "on_vsc", "repo_root", "project_root", "outputs_dir", "results_dir"):
        assert key in info and info[key]


def test_workspace_requires_scratch_on_vsc(tmp_path, monkeypatch):
    monkeypatch.setenv("VSC_DATA", str(tmp_path / "data"))
    with pytest.raises(ValueError, match="VSC_SCRATCH"):
        paths.workspace_dir("job-1")
    monkeypatch.setenv("VSC_SCRATCH", str(tmp_path / "scratch"))
    assert paths.workspace_dir("job-1") == tmp_path / "scratch" / paths.PROJECT_NAME / "job-1"


@pytest.mark.parametrize("location", ["VSC_DATA", "VSC_HOME", "VSC_SCRATCH", "VSC_SCRATCH_NODE"])
def test_project_cannot_be_redirected_into_other_tiers(tmp_path, monkeypatch, location):
    monkeypatch.setenv("VSC_DATA", str(tmp_path / "data"))
    monkeypatch.setenv(location, str(tmp_path / location))
    monkeypatch.setenv(paths.PROJECT_ENV_VARS[0], str(tmp_path / location / "assets"))
    with pytest.raises(ValueError, match="separate"):
        paths.runtimes_dir("image.sif")


def test_runtime_cache_and_inputs_use_project_only(isolated_output, monkeypatch):
    monkeypatch.setattr(paths, "REPO_ROOT", isolated_output / "checkout")
    expected = isolated_output / "staging" / paths.PROJECT_NAME
    assert paths.runtimes_dir("image.sif") == expected / "runtimes/image.sif"
    assert paths.cache_dir("models") == expected / "cache/models"
    local = paths.REPO_ROOT / "data/raw/example.csv"
    local.parent.mkdir(parents=True)
    local.write_text("stale DATA input")
    assert paths.find_input("raw", "example.csv") is None


def test_relative_project_root_is_rejected_on_vsc(isolated_output, monkeypatch):
    monkeypatch.setenv(paths.PROJECT_ENV_VARS[0], "relative")
    with pytest.raises(ValueError, match="absolute"):
        paths.project_root()


@pytest.mark.parametrize("filesystem", ["lustre", "gpfs"])
def test_durable_choice_is_explicit_and_execution_does_not_redirect_it(
    tmp_path, monkeypatch, filesystem
):
    monkeypatch.setenv("VSC_DATA", str(tmp_path / "data"))
    durable = tmp_path / filesystem / "allocation"
    other = tmp_path / ("gpfs" if filesystem == "lustre" else "lustre") / "allocation"
    monkeypatch.setenv(paths.PROJECT_ENV_VARS[0], str(durable))
    monkeypatch.setenv("VSC_PROJECT_GPFS1", str(other))
    monkeypatch.setenv("VSC_PROJECT_LUSTRE1", str(other))
    assert paths.execution_root() == durable / paths.PROJECT_NAME
    work = tmp_path / "native-scratch/job-123"
    monkeypatch.setenv(paths.EXECUTION_ENV_VARS[0], str(work))
    assert paths.execution_dir("data/raw") == work / "data/raw"
    assert paths.raw_dir() == durable / paths.PROJECT_NAME / "data/raw"
    assert paths.results_dir().is_relative_to(durable)
    assert paths.runtimes_dir().is_relative_to(durable)
    with pytest.raises(ValueError):
        paths.execution_dir("../escape")


def test_execution_override_keeps_workstation_defaults(monkeypatch):
    assert paths.execution_root() == paths.REPO_ROOT
    monkeypatch.setenv(paths.EXECUTION_ENV_VARS[0], "working")
    assert paths.execution_root() == paths.REPO_ROOT / "working"
    assert paths.results_dir() == paths.REPO_ROOT / "output/results"


@pytest.mark.parametrize("location", ["VSC_DATA", "VSC_HOME"])
def test_cluster_execution_rejects_small_storage(tmp_path, monkeypatch, location):
    monkeypatch.setenv("VSC_DATA", str(tmp_path / "data"))
    monkeypatch.setenv(location, str(tmp_path / location))
    monkeypatch.setenv(paths.EXECUTION_ENV_VARS[0], str(tmp_path / location / "job"))
    with pytest.raises(ValueError, match="separate"):
        paths.execution_root()


def test_site_project_mounts_do_not_choose_authority(tmp_path, monkeypatch):
    monkeypatch.setenv("VSC_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("VSC_PROJECT_GPFS1", str(tmp_path / "gpfs"))
    monkeypatch.setenv("VSC_PROJECT_LUSTRE1", str(tmp_path / "lustre"))
    with pytest.raises(ValueError, match="allocated"):
        paths.project_root()


def test_cluster_execution_requires_absolute_override(isolated_output, monkeypatch):
    monkeypatch.setenv(paths.EXECUTION_ENV_VARS[0], "relative")
    with pytest.raises(ValueError, match="absolute"):
        paths.execution_root()


def test_site_aliases_resolve_before_project_paths(tmp_path, monkeypatch):
    import os
    import subprocess

    target = tmp_path / "mount"
    target.mkdir()
    alias = tmp_path / "site"
    if os.name == "nt":
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(alias), str(target)], check=True, capture_output=True
        )
    else:
        alias.symlink_to(target, target_is_directory=True)
    try:
        monkeypatch.setenv("VSC_DATA", str(alias / "data"))
        monkeypatch.setenv("VSC_SCRATCH", str(alias / "scratch"))
        assert paths.outputs_dir() == target / "data" / paths.PROJECT_NAME / "output"
        assert paths.scratch_root() == target / "scratch"
        monkeypatch.delenv("VSC_DATA")
        monkeypatch.setenv("PROJECT_WORK_DIR", str(alias / "work"))
        with pytest.raises(ValueError):
            paths.work_dir(claim=True)
        assert not (target / "work").exists()
        monkeypatch.setattr(paths, "outputs_dir", lambda: tmp_path)
        with pytest.raises(ValueError, match="linked path"):
            paths.figures_dir("site/report")
    finally:
        if os.name == "nt":
            alias.rmdir()
        else:
            alias.unlink()


def test_temporary_workspace_isolation(tmp_path, monkeypatch, workstation):
    monkeypatch.setenv("PROJECT_WORK_DIR", str(tmp_path / "work"))
    with paths.temporary_workspace("gemini") as first:
        (first / "file").touch()
        with paths.temporary_workspace("gemini") as second:
            (second / "nested").mkdir()
            (second / "nested" / "test").touch()
        assert not second.exists()
        assert (first / "file").exists()
    assert not first.exists()


def test_preserve_failure_and_hardlinks(tmp_path, monkeypatch, workstation):
    monkeypatch.setenv("PROJECT_WORK_DIR", str(tmp_path / "work"))
    with pytest.raises(RuntimeError), paths.temporary_workspace("codex") as failed:
        (failed / "evidence").touch()
        raise RuntimeError("diagnostic")
    with paths.temporary_workspace("claude") as other:
        (other / "shared").hardlink_to(failed / "evidence")
    assert (other / "shared").exists()
    assert (failed / "evidence").exists()


def test_preserve_replaced_or_protected_run(tmp_path, monkeypatch, workstation):
    monkeypatch.setenv("PROJECT_WORK_DIR", str(tmp_path / "work"))
    with paths.temporary_workspace() as run:
        run.rename(tmp_path / "previous")
        run.mkdir()
        (run / "foreign").touch()
    assert (run / "foreign").exists()
    with paths.temporary_workspace("other") as protected:
        (protected / "recovery").mkdir()
    assert (protected / "recovery").exists()
