# Local Builds Scheduler
# Copyright 2026 Silviu Ardelean
# SPDX-License-Identifier: Apache-2.0
"""
Unit tests for the configuration module (loading and validation).
"""

from pathlib import Path
import pytest
from lbs.config import (
    load_config,
    validate_config,
    ConfigError,
    BuildStatus,
    resolve_status_path,
)


def test_valid_config_loading(tmp_path):
    """A valid YAML config should load and construct the dataclasses with correct types."""
    config_file = tmp_path / "valid_config.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    yaml_content = f"""
    settings:
      stop_on_failure: true
      log_dir: "custom_logs"
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands:
          - "echo 'hello'"
        env:
          KEY: "value"
    """
    config_file.write_text(yaml_content, encoding="utf-8")

    config = load_config(config_file)
    assert config.settings.stop_on_failure is True
    assert config.settings.log_dir == "custom_logs"
    assert len(config.jobs) == 1
    assert config.jobs[0].name == "job-1"
    assert Path(config.jobs[0].cwd) == workspace_dir
    assert config.jobs[0].commands == ["echo 'hello'"]
    assert config.jobs[0].env == {"KEY": "value"}


def test_valid_config_defaults(tmp_path):
    """Optional sections (settings, env) should apply default values automatically."""
    config_file = tmp_path / "defaults_config.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    yaml_content = f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands:
          - "echo 'hello'"
    """
    config_file.write_text(yaml_content, encoding="utf-8")

    config = load_config(config_file)
    # Defaults should be applied
    assert config.settings.stop_on_failure is False
    assert config.settings.log_dir == "logs"
    assert config.jobs[0].env == {}


def test_non_existent_config_file():
    """Validating or loading a non-existent file should raise ConfigError."""
    with pytest.raises(ConfigError) as exc:
        load_config("does_not_exist_at_all.yaml")
    assert "Config file does not exist" in str(exc.value)


def test_invalid_yaml_syntax(tmp_path):
    """Syntactically malformed YAML should raise ConfigError."""
    config_file = tmp_path / "bad_syntax.yaml"
    config_file.write_text("jobs: [name: {unclosed_brace", encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "Invalid YAML syntax" in str(exc.value)


def test_empty_config_file(tmp_path):
    """An empty configuration file should raise ConfigError."""
    config_file = tmp_path / "empty.yaml"
    config_file.write_text("", encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "Configuration file is empty" in str(exc.value)


def test_missing_jobs_section(tmp_path):
    """Config missing the 'jobs' section should raise ConfigError."""
    config_file = tmp_path / "no_jobs.yaml"
    config_file.write_text("settings: {stop_on_failure: true}",
                           encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "Configuration is missing 'jobs' section" in str(exc.value)


def test_duplicate_job_names(tmp_path):
    """Job names must be unique. Duplicates should raise ConfigError."""
    config_file = tmp_path / "duplicate_jobs.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    yaml_content = f"""
    jobs:
      - name: build-job
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
      - name: build-job
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 2"]
    """
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "Duplicate job name: 'build-job'" in str(exc.value)


def test_cwd_directory_must_exist(tmp_path):
    """A non-existent working directory (cwd) should raise ConfigError."""
    config_file = tmp_path / "missing_cwd.yaml"
    non_existent_path = tmp_path / "does_not_exist_folder"

    yaml_content = f"""
    jobs:
      - name: bad-cwd-job
        cwd: "{non_existent_path.as_posix()}"
        commands: ["echo 1"]
    """
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "checkout' directory does not exist" in str(exc.value)


def test_empty_commands_list(tmp_path):
    """An empty commands list should raise ConfigError."""
    config_file = tmp_path / "empty_commands.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    yaml_content = f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: []
    """
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "commands' list cannot be empty" in str(exc.value)


def test_env_non_string_values(tmp_path):
    """Environment variable values that are parsed as non-strings should raise ConfigError."""
    config_file = tmp_path / "bad_env_value.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    # YAML parses 8080 as int, not str
    yaml_content = f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        env:
          PORT: 8080
    """
    config_file.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "env' value for 'PORT' must be a string" in str(exc.value)


def test_config_retries_validation(tmp_path):
    """Verify that retries and retry_delay_seconds are validated properly."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    # 1. Negative retries should fail
    config_file1 = tmp_path / "bad_retries.yaml"
    config_file1.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        retries: -1
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file1)
    assert "retries' field must be a non-negative integer" in str(exc.value)

    # 2. Non-integer retries (e.g. float) should fail
    config_file2 = tmp_path / "bad_retries_float.yaml"
    config_file2.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        retries: 2.5
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file2)
    assert "retries' field must be a non-negative integer" in str(exc.value)

    # 3. Boolean retries (e.g. true) should fail
    config_file3 = tmp_path / "bad_retries_bool.yaml"
    config_file3.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        retries: true
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file3)
    assert "retries' field must be a non-negative integer" in str(exc.value)

    # 4. Negative retry_delay_seconds should fail
    config_file4 = tmp_path / "bad_delay.yaml"
    config_file4.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        retry_delay_seconds: -10
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file4)
    assert "retry_delay_seconds' field must be a non-negative finite number" in str(
        exc.value)

    # 5. Boolean retry_delay_seconds should fail
    config_file5 = tmp_path / "bad_delay_bool.yaml"
    config_file5.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        retry_delay_seconds: false
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file5)
    assert "retry_delay_seconds' field must be a non-negative finite number" in str(
        exc.value)

    # 5b. Infinite retry_delay_seconds should fail
    config_file5b = tmp_path / "bad_delay_inf.yaml"
    config_file5b.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        retry_delay_seconds: .inf
    """,
                             encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file5b)
    assert "retry_delay_seconds' field must be a non-negative finite number" in str(
        exc.value)

    # 5c. NaN retry_delay_seconds should fail
    config_file5c = tmp_path / "bad_delay_nan.yaml"
    config_file5c.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        retry_delay_seconds: .nan
    """,
                             encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file5c)
    assert "retry_delay_seconds' field must be a non-negative finite number" in str(
        exc.value)

    # 6. Valid float and integer parameters should load successfully
    config_file6 = tmp_path / "good_retries.yaml"
    config_file6.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        retries: 3
        retry_delay_seconds: 1.5
    """,
                            encoding="utf-8")
    config = load_config(config_file6)
    assert config.jobs[0].retries == 3
    assert config.jobs[0].retry_delay_seconds == 1.5


def test_config_timeout_validation(tmp_path):
    """Verify that command_timeout_minutes is validated properly."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    # 1. Negative timeout should fail
    config_file1 = tmp_path / "bad_timeout.yaml"
    config_file1.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        command_timeout_minutes: -10
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file1)
    assert "command_timeout_minutes' field must be a positive finite number" in str(
        exc.value)

    # 2. Zero timeout should fail
    config_file2 = tmp_path / "zero_timeout.yaml"
    config_file2.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        command_timeout_minutes: 0
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file2)
    assert "command_timeout_minutes' field must be a positive finite number" in str(
        exc.value)

    # 3. Boolean timeout should fail
    config_file3 = tmp_path / "bool_timeout.yaml"
    config_file3.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        command_timeout_minutes: true
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file3)
    assert "command_timeout_minutes' field must be a positive finite number" in str(
        exc.value)

    # 3b. Infinite timeout should fail
    config_file3b = tmp_path / "bad_timeout_inf.yaml"
    config_file3b.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        command_timeout_minutes: .inf
    """,
                             encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file3b)
    assert "command_timeout_minutes' field must be a positive finite number" in str(
        exc.value)

    # 3c. NaN timeout should fail
    config_file3c = tmp_path / "bad_timeout_nan.yaml"
    config_file3c.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        command_timeout_minutes: .nan
    """,
                             encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file3c)
    assert "command_timeout_minutes' field must be a positive finite number" in str(
        exc.value)

    # 4. Valid timeout should load successfully
    config_file4 = tmp_path / "good_timeout.yaml"
    config_file4.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        command_timeout_minutes: 2.5
    """,
                            encoding="utf-8")
    config = load_config(config_file4)
    assert config.jobs[0].command_timeout_minutes == 2.5


def test_config_notifications_validation(tmp_path):
    """Verify that notification configuration options are parsed and validated properly."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    # 1. Valid notifications load
    config_file1 = tmp_path / "good_notif.yaml"
    config_file1.write_text(f"""
    settings:
      notifications:
        on_success: false
        desktop: true
        slack_webhook: "https://hooks.slack.com/services/123"
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """,
                            encoding="utf-8")
    config = load_config(config_file1)
    notif = config.settings.notifications
    assert notif.on_success is False
    assert notif.on_failure is True  # Default
    assert notif.desktop is True
    assert notif.slack_webhook == "https://hooks.slack.com/services/123"
    assert notif.discord_webhook is None

    # 2. Invalid webhook type should fail
    config_file2 = tmp_path / "bad_webhook_type.yaml"
    config_file2.write_text(f"""
    settings:
      notifications:
        slack_webhook: 12345
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file2)
    assert "slack_webhook' notification setting must be a non-empty string or null" in str(
        exc.value)

    # 3. Invalid webhook URL scheme should fail
    config_file3 = tmp_path / "bad_webhook_scheme.yaml"
    config_file3.write_text(f"""
    settings:
      notifications:
        discord_webhook: "ftp://discord.com/api"
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file3)
    assert "discord_webhook' notification setting must be a valid http/https URL" in str(
        exc.value)

    # 4. Invalid boolean setting should fail
    config_file4 = tmp_path / "bad_notif_bool.yaml"
    config_file4.write_text(f"""
    settings:
      notifications:
        on_failure: "yes"
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """,
                            encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file4)
    assert "on_failure' notification setting must be a boolean" in str(
        exc.value)


def test_config_notifications_merge_override(tmp_path):
    """Verify that values in a separate notifications file override/merge settings from the main config."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    config_file = tmp_path / "main_config.yaml"
    config_file.write_text(f"""
    settings:
      notifications:
        on_success: false
        desktop: false
        slack_webhook: "https://hooks.slack.com/services/original"
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    notif_file = tmp_path / "notif_override.yaml"
    notif_file.write_text("""
    on_success: true
    desktop: true
    slack_webhook: "https://hooks.slack.com/services/overridden"
    email:
      smtp_host: "smtp.example.com"
      sender: "sender@example.com"
      recipients: ["user@example.com"]
    """, encoding="utf-8")

    config = load_config(config_file, notifications_path=notif_file)
    notif = config.settings.notifications
    assert notif.on_success is True
    assert notif.on_failure is True  # preserved default
    assert notif.desktop is True
    assert notif.slack_webhook == "https://hooks.slack.com/services/overridden"
    assert notif.email.smtp_host == "smtp.example.com"
    assert notif.email.sender == "sender@example.com"
    assert notif.email.recipients == ["user@example.com"]


def test_config_notifications_merge_wrapped(tmp_path):
    """Verify that notifications config with a root 'notifications' key is merged correctly."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    config_file = tmp_path / "main_config.yaml"
    config_file.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    notif_file = tmp_path / "notif_wrapped.yaml"
    notif_file.write_text("""
    notifications:
      desktop: true
      slack_webhook: "https://hooks.slack.com/services/wrapped"
    """, encoding="utf-8")

    config = load_config(config_file, notifications_path=notif_file)
    notif = config.settings.notifications
    assert notif.desktop is True
    assert notif.slack_webhook == "https://hooks.slack.com/services/wrapped"


def test_config_notifications_default_cwd(tmp_path, monkeypatch):
    """Verify that default notifications.yaml in CWD is automatically loaded and merged."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    # Move working directory to tmp_path
    monkeypatch.chdir(tmp_path)

    config_file = tmp_path / "main_config.yaml"
    config_file.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    default_notif_file = tmp_path / "notifications.yaml"
    default_notif_file.write_text("""
    desktop: true
    """, encoding="utf-8")

    config = load_config(config_file)
    assert config.settings.notifications.desktop is True


def test_config_notifications_missing_file(tmp_path):
    """Verify that a non-existent explicit notifications file path raises ConfigError."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    config_file = tmp_path / "main_config.yaml"
    config_file.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(
            config_file,
            notifications_path=tmp_path / "non_existent_notif.yaml",
        )
    assert "Notifications config file does not exist" in str(exc.value)


def test_config_notifications_malformed_yaml(tmp_path):
    """Verify that a malformed notifications YAML file raises ConfigError."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    config_file = tmp_path / "main_config.yaml"
    config_file.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    notif_file = tmp_path / "malformed.yaml"
    notif_file.write_text("invalid_key: [unclosed_brace", encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file, notifications_path=notif_file)
    assert "Invalid notifications YAML syntax" in str(exc.value)


def test_config_notifications_not_a_dict(tmp_path):
    """Verify that a notifications file that is not a dictionary raises ConfigError."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    config_file = tmp_path / "main_config.yaml"
    config_file.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    notif_file = tmp_path / "not_dict.yaml"
    notif_file.write_text("- list_item", encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file, notifications_path=notif_file)
    assert "Notifications configuration must be a YAML dictionary" in str(exc.value)


def test_config_env_var_interpolation(tmp_path, monkeypatch):
    """Verify that environment variables referenced via ${VAR} or $VAR are interpolated in the config."""
    monkeypatch.setenv("TEST_LBS_LOG_DIR", "env_logs")
    monkeypatch.setenv("TEST_LBS_WEBHOOK", "https://hooks.slack.com/services/env")

    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    config_file = tmp_path / "env_config.yaml"
    config_file.write_text(f"""
    settings:
      log_dir: "${{TEST_LBS_LOG_DIR}}"
      notifications:
        slack_webhook: "$TEST_LBS_WEBHOOK"
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    config = load_config(config_file)
    assert config.settings.log_dir == "env_logs"
    assert config.settings.notifications.slack_webhook == "https://hooks.slack.com/services/env"


def test_config_build_it_validation(tmp_path):
    """Verify that the job build_it field is validated properly."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    # 1. build_it explicitly set to True
    config_file1 = tmp_path / "build_it_true.yaml"
    config_file1.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        build_it: true
    """, encoding="utf-8")
    config1 = load_config(config_file1)
    assert config1.jobs[0].build_it is True

    # 2. build_it explicitly set to False
    config_file2 = tmp_path / "build_it_false.yaml"
    config_file2.write_text(f"""
    jobs:
      - name: job-2
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 2"]
        build_it: false
    """, encoding="utf-8")
    config2 = load_config(config_file2)
    assert config2.jobs[0].build_it is False

    # 3. build_it not specified (defaults to True)
    config_file3 = tmp_path / "build_it_default.yaml"
    config_file3.write_text(f"""
    jobs:
      - name: job-3
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 3"]
    """, encoding="utf-8")
    config3 = load_config(config_file3)
    assert config3.jobs[0].build_it is True

    # 4. build_it with non-boolean should raise ConfigError
    config_file4 = tmp_path / "build_it_invalid.yaml"
    config_file4.write_text(f"""
    jobs:
      - name: job-4
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 4"]
        build_it: "yes"
    """, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file4)
    assert "build_it' field must be a boolean" in str(exc.value)


def test_config_phases_validation(tmp_path):
    """Verify parsing and validation of multi-phase job definitions."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    # 1. Valid phases configuration
    config_file1 = tmp_path / "phased_config.yaml"
    config_file1.write_text(f"""
    jobs:
      - name: job-phased
        cwd: "{workspace_dir.as_posix()}"
        phases:
          sync:
            - "echo syncing"
          build:
            - "echo building"
    """, encoding="utf-8")
    config1 = load_config(config_file1)
    job1 = config1.jobs[0]
    assert "sync" in job1.phases
    assert "build" in job1.phases
    assert job1.phases["sync"] == ["echo syncing"]
    assert job1.phases["build"] == ["echo building"]
    assert job1.commands == ["echo syncing", "echo building"]

    # 2. Specifying both commands and phases should fail
    config_file2 = tmp_path / "both_commands_phases.yaml"
    config_file2.write_text(f"""
    jobs:
      - name: job-both
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
        phases:
          sync: ["echo 1"]
    """, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file2)
    assert "cannot specify both 'commands' and 'phases'" in str(exc.value)

    # 3. Specifying neither commands nor phases should fail
    config_file3 = tmp_path / "neither_commands_phases.yaml"
    config_file3.write_text(f"""
    jobs:
      - name: job-neither
        cwd: "{workspace_dir.as_posix()}"
    """, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file3)
    assert "must specify either 'commands' or 'phases'" in str(exc.value)

    # 4. Empty phases dictionary should fail
    config_file4 = tmp_path / "empty_phases.yaml"
    config_file4.write_text(f"""
    jobs:
      - name: job-empty-phases
        cwd: "{workspace_dir.as_posix()}"
        phases: {{}}
    """, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file4)
    assert "phases' dictionary cannot be empty" in str(exc.value)


def test_settings_default_verbose_and_quiet():
    """Settings dataclass should have verbose=True and quiet=False by default."""
    from lbs.config import Settings
    s = Settings()
    assert s.verbose is True
    assert s.quiet is False


def test_config_quiet_setting_true(tmp_path):
    """YAML settings with quiet: true should result in quiet=True and verbose=False."""
    config_file = tmp_path / "quiet.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    settings:
      quiet: true
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")
    config = load_config(config_file)
    assert config.settings.quiet is True
    assert config.settings.verbose is False


def test_config_quiet_setting_false(tmp_path):
    """YAML settings with quiet: false should result in quiet=False and verbose=True."""
    config_file = tmp_path / "not_quiet.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    settings:
      quiet: false
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")
    config = load_config(config_file)
    assert config.settings.quiet is False
    assert config.settings.verbose is True


def test_config_quiet_precedence_over_verbose(tmp_path):
    """If both quiet: true and verbose: true are set, quiet should take precedence (verbose=False)."""
    config_file = tmp_path / "precedence.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    settings:
      quiet: true
      verbose: true
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")
    config = load_config(config_file)
    assert config.settings.quiet is True
    assert config.settings.verbose is False


def test_config_invalid_quiet_type(tmp_path):
    """Setting quiet to a non-boolean value should raise a ConfigError."""
    config_file = tmp_path / "invalid_quiet.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    settings:
      quiet: "yes"
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "'quiet' setting must be a boolean" in str(exc.value)


def test_settings_default_system_resources():
    """Settings dataclass should include default system resource config values."""
    from lbs.config import Settings

    settings = Settings()
    resources = settings.system_resources
    assert resources.enabled is True
    assert resources.cpu_interval_seconds == 1.0
    assert resources.memory_interval_seconds == 30.0
    assert resources.disk_io_interval_seconds == 3.0
    assert resources.disk_free_interval_seconds == 300.0
    assert resources.disk_io_enabled is True


def test_config_system_resources_defaults(tmp_path):
    """When omitted, system_resources should load with default values."""
    config_file = tmp_path / "system_resources_defaults.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    config = load_config(config_file)
    resources = config.settings.system_resources
    assert resources.enabled is True
    assert resources.cpu_interval_seconds == 1.0
    assert resources.memory_interval_seconds == 30.0
    assert resources.disk_io_interval_seconds == 3.0
    assert resources.disk_free_interval_seconds == 300.0
    assert resources.disk_io_enabled is True


def test_config_system_resources_partial_override(tmp_path):
    """Specified system_resources keys should override only those defaults."""
    config_file = tmp_path / "system_resources_partial.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    settings:
      system_resources:
        enabled: false
        cpu_interval_seconds: 7
        disk_io_enabled: false
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    config = load_config(config_file)
    resources = config.settings.system_resources
    assert resources.enabled is False
    assert resources.cpu_interval_seconds == 7
    assert resources.memory_interval_seconds == 30.0
    assert resources.disk_io_interval_seconds == 3.0
    assert resources.disk_free_interval_seconds == 300.0
    assert resources.disk_io_enabled is False


def test_config_system_resources_must_be_dictionary(tmp_path):
    """A non-dictionary system_resources setting should raise ConfigError."""
    config_file = tmp_path / "system_resources_invalid_type.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    settings:
      system_resources: true
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "'system_resources' setting must be a dictionary" in str(exc.value)


def test_config_system_resources_boolean_fields_validation(tmp_path):
    """Invalid boolean values in system_resources should raise ConfigError."""
    config_file = tmp_path / "system_resources_bad_bool.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    settings:
      system_resources:
        enabled: "yes"
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "'enabled' system_resources setting must be a boolean" in str(exc.value)


def test_config_system_resources_interval_validation(tmp_path):
    """Invalid system_resources intervals should raise ConfigError."""
    config_file = tmp_path / "system_resources_bad_interval.yaml"
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()
    config_file.write_text(f"""
    settings:
      system_resources:
        cpu_interval_seconds: 0
    jobs:
      - name: job-1
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo 1"]
    """, encoding="utf-8")

    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "'cpu_interval_seconds' system_resources setting must be a positive finite number" in str(
        exc.value
    )

def test_build_status_enum():
    """Verify BuildStatus enum members, string conversion, and equality."""
    assert BuildStatus.PENDING == "PENDING"
    assert BuildStatus.RUNNING == "RUNNING"
    assert BuildStatus.FAILED == "FAILED"
    assert BuildStatus.DONE == "DONE"
    assert BuildStatus.SKIPPED == "SKIPPED"
    assert str(BuildStatus.DONE) == "BuildStatus.DONE"
    assert BuildStatus.DONE.value == "DONE"
    # Ensure it inherits from str for easy JSON serialization
    assert isinstance(BuildStatus.DONE, str)


def test_resolve_status_path():
    """Verify profile-scoped status path resolution and fallbacks."""
    # 1. Profile-specific string path
    p1 = resolve_status_path("logs", "configs/build-debug.yaml")
    assert p1 == Path("logs/lbs_status_build-debug.json")

    # 2. Profile-specific Path object with nested directories
    p2 = resolve_status_path(Path("custom_logs"), Path("/workspace/configs/nightly-release.yaml"))
    assert p2 == Path("custom_logs/lbs_status_nightly-release.json")

    # 3. None config_file fallback
    p3 = resolve_status_path("logs", None)
    assert p3 == Path("logs/lbs_status.json")

    # 4. Default argument fallback
    p4 = resolve_status_path("logs")
    assert p4 == Path("logs/lbs_status.json")

    # 5. Empty string fallback
    p5 = resolve_status_path(Path("logs"), "   ")
    assert p5 == Path("logs/lbs_status.json")


def test_disabled_job_skips_cwd_existence_check(tmp_path):
    """A job with build_it: false should not fail validation when its cwd does not exist on disk."""
    config_file = tmp_path / "disabled_missing_cwd.yaml"
    workspace_dir = tmp_path / "existing_workspace"
    workspace_dir.mkdir()
    missing_dir = tmp_path / "deleted_clone"

    yaml_content = f"""
    jobs:
      - name: active-job
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo active"]
        build_it: true
      - name: disabled-job
        cwd: "{missing_dir.as_posix()}"
        commands: ["echo disabled"]
        build_it: false
    """
    config_file.write_text(yaml_content, encoding="utf-8")

    config = load_config(config_file)
    assert len(config.jobs) == 2
    assert config.jobs[1].name == "disabled-job"
    assert config.jobs[1].build_it is False

    # Schema validation still applies to disabled jobs (e.g. empty cwd string)
    bad_schema_file = tmp_path / "disabled_empty_cwd.yaml"
    bad_schema_file.write_text("""
    jobs:
      - name: disabled-job
        cwd: "   "
        commands: ["echo disabled"]
        build_it: false
    """, encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_config(bad_schema_file)
    assert "checkout' field must be a non-empty string" in str(exc.value)


def test_load_config_check_cwd_false_and_job_filter(tmp_path):
    """Verify check_cwd=False and job_filter skip disk existence checks as expected."""
    config_file = tmp_path / "multi_cwd.yaml"
    workspace_dir = tmp_path / "existing_workspace"
    workspace_dir.mkdir()
    missing_dir = tmp_path / "missing_workspace"

    yaml_content = f"""
    jobs:
      - name: job-present
        cwd: "{workspace_dir.as_posix()}"
        commands: ["echo present"]
      - name: job-missing
        cwd: "{missing_dir.as_posix()}"
        commands: ["echo missing"]
    """
    config_file.write_text(yaml_content, encoding="utf-8")

    # 1. Default check_cwd=True without filter fails on job-missing
    with pytest.raises(ConfigError) as exc:
        load_config(config_file)
    assert "Job 'job-missing' 'checkout' directory does not exist" in str(exc.value)

    # 2. check_cwd=False succeeds even though job-missing is enabled and missing on disk
    config_no_check = load_config(config_file, check_cwd=False)
    assert len(config_no_check.jobs) == 2

    # 3. job_filter=["job-present"] succeeds because job-missing is not selected
    config_filtered = load_config(config_file, job_filter=["job-present"])
    assert len(config_filtered.jobs) == 2

    # 4. job_filter=["job-missing"] fails because the selected job's cwd is missing
    with pytest.raises(ConfigError) as exc2:
        load_config(config_file, job_filter=["job-missing"])
    assert "Job 'job-missing' 'checkout' directory does not exist" in str(exc2.value)


def test_config_resume_setup_commands_valid_and_default(tmp_path):
    """Verify resume_setup_commands loads valid lists, defaults to [], and works with commands and phases."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    cfg_path = tmp_path / "resume_setup.yaml"
    cfg_path.write_text(
        f"""
        jobs:
          - name: job-default
            cwd: "{workspace_dir.as_posix()}"
            commands:
              - "echo hello"
          - name: job-with-setup
            cwd: "{workspace_dir.as_posix()}"
            resume_setup_commands:
              - "call neo.bat"
              - "call extra_env.bat"
            phases:
              sync:
                - "call neo.bat"
                - "call git fetch origin"
              build:
                - "call neo.bat"
                - "call python3 build.py"
        """,
        encoding="utf-8",
    )

    config = load_config(cfg_path)
    assert config.jobs[0].resume_setup_commands == []
    assert config.jobs[1].resume_setup_commands == ["call neo.bat", "call extra_env.bat"]


@pytest.mark.parametrize(
    ("raw_yaml_value", "expected_error"),
    [
        ('"call neo.bat"', "'resume_setup_commands' field must be a list"),
        ('[""]', "entry at index 0 must be a non-empty string"),
        ('["   "]', "entry at index 0 must be a non-empty string"),
        ('["call neo.bat", 123]', "entry at index 1 must be a non-empty string"),
        ('["call neo.bat", null]', "entry at index 1 must be a non-empty string"),
    ],
)
def test_config_resume_setup_commands_validation_errors(
    tmp_path, raw_yaml_value, expected_error
):
    """Reject non-list, empty/whitespace, and non-string entries in resume_setup_commands."""
    workspace_dir = tmp_path / "workspace"
    workspace_dir.mkdir()

    cfg_path = tmp_path / "bad_setup.yaml"
    cfg_path.write_text(
        f"""
        jobs:
          - name: bad-job
            cwd: "{workspace_dir.as_posix()}"
            resume_setup_commands: {raw_yaml_value}
            commands:
              - "echo hi"
        """,
        encoding="utf-8",
    )

    with pytest.raises(ConfigError) as exc:
        load_config(cfg_path)
    assert expected_error in str(exc.value)


# ---------------------------------------------------------------------------
# REFACTOR-001: Shared job settings ('common') and 'cwd' -> 'checkout'
# ---------------------------------------------------------------------------


def test_legacy_cwd_loads_with_future_warning(tmp_path):
    """Profile without 'common' and using 'cwd' loads identically with FutureWarning."""
    workspace = tmp_path / "ws"
    workspace.mkdir()
    cfg = tmp_path / "legacy.yaml"
    cfg.write_text(
        f"""
        jobs:
          - name: legacy-job
            cwd: "{workspace.as_posix()}"
            commands:
              - "echo legacy"
        """,
        encoding="utf-8",
    )

    with pytest.warns(
        FutureWarning,
        match="Job 'legacy-job': 'cwd' is deprecated, use 'checkout'",
    ):
        config = load_config(cfg)

    assert len(config.jobs) == 1
    assert config.jobs[0].name == "legacy-job"
    assert Path(config.jobs[0].cwd) == workspace
    assert config.jobs[0].commands == ["echo legacy"]


def test_checkout_key_loads_without_warning(tmp_path):
    """Profile with 'checkout' sets Job.cwd and emits no deprecation warning."""
    import warnings

    workspace = tmp_path / "ws"
    workspace.mkdir()
    cfg = tmp_path / "checkout.yaml"
    cfg.write_text(
        f"""
        jobs:
          - name: modern-job
            checkout: "{workspace.as_posix()}"
            commands:
              - "echo modern"
        """,
        encoding="utf-8",
    )

    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        config = load_config(cfg)

    assert not [w for w in recorded if issubclass(w.category, FutureWarning)]
    assert Path(config.jobs[0].cwd) == workspace


def test_checkout_and_cwd_on_same_job_raises(tmp_path):
    """Specifying both 'checkout' and 'cwd' on a job raises ConfigError."""
    workspace = tmp_path / "ws"
    workspace.mkdir()
    cfg = tmp_path / "both.yaml"
    cfg.write_text(
        f"""
        jobs:
          - name: dual-job
            checkout: "{workspace.as_posix()}"
            cwd: "{workspace.as_posix()}"
            commands: ["echo hi"]
        """,
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="specifies both 'checkout' and 'cwd'"):
        load_config(cfg)


def test_neither_checkout_nor_cwd_raises_mentioning_checkout(tmp_path):
    """Missing both 'checkout' and 'cwd' raises ConfigError mentioning 'checkout'."""
    cfg = tmp_path / "neither.yaml"
    cfg.write_text(
        """
        jobs:
          - name: missing-dir-job
            commands: ["echo hi"]
        """,
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="missing 'checkout' field"):
        load_config(cfg)


def test_nonexistent_checkout_enabled_vs_disabled(tmp_path):
    """Non-existent 'checkout' fails for enabled jobs, skipped for build_it: false."""
    missing = tmp_path / "does_not_exist"

    enabled_cfg = tmp_path / "enabled.yaml"
    enabled_cfg.write_text(
        f"""
        jobs:
          - name: active-job
            checkout: "{missing.as_posix()}"
            commands: ["echo hi"]
        """,
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="'checkout' directory does not exist"):
        load_config(enabled_cfg)

    disabled_cfg = tmp_path / "disabled.yaml"
    disabled_cfg.write_text(
        f"""
        jobs:
          - name: inactive-job
            checkout: "{missing.as_posix()}"
            build_it: false
            commands: ["echo hi"]
        """,
        encoding="utf-8",
    )
    config = load_config(disabled_cfg)
    assert config.jobs[0].build_it is False
    assert Path(config.jobs[0].cwd) == missing


def test_common_phases_inherited_and_partial_override_preserves_order(tmp_path):
    """common.phases is inherited; overriding phases.build preserves phase order."""
    ws_a = tmp_path / "a"
    ws_b = tmp_path / "b"
    ws_a.mkdir()
    ws_b.mkdir()
    cfg = tmp_path / "common_phases.yaml"
    cfg.write_text(
        f"""
        common:
          resume_setup_commands:
            - "call env.bat"
          phases:
            sync:
              - "call env.bat"
              - "call sync-step"
            build:
              - "call env.bat"
              - "call build-debug"
        jobs:
          - name: job-a
            checkout: "{ws_a.as_posix()}"
          - name: job-b
            checkout: "{ws_b.as_posix()}"
            phases:
              build:
                - "call env.bat"
                - "call build-release"
        """,
        encoding="utf-8",
    )

    config = load_config(cfg)
    assert config.jobs[0].resume_setup_commands == ["call env.bat"]
    assert list(config.jobs[0].phases.keys()) == ["sync", "build"]
    assert config.jobs[0].phases["sync"] == ["call env.bat", "call sync-step"]
    assert config.jobs[0].phases["build"] == ["call env.bat", "call build-debug"]

    assert list(config.jobs[1].phases.keys()) == ["sync", "build"]
    assert config.jobs[1].phases["sync"] == ["call env.bat", "call sync-step"]
    assert config.jobs[1].phases["build"] == ["call env.bat", "call build-release"]


def test_common_phases_list_replacement(tmp_path):
    """Overriding phases.sync replaces the inherited list completely."""
    ws = tmp_path / "ws"
    ws.mkdir()
    cfg = tmp_path / "replace_list.yaml"
    cfg.write_text(
        f"""
        common:
          phases:
            sync:
              - "step-1"
              - "step-2"
            build:
              - "build-1"
        jobs:
          - name: job-1
            checkout: "{ws.as_posix()}"
            phases:
              sync:
                - "custom-sync-only"
        """,
        encoding="utf-8",
    )

    config = load_config(cfg)
    assert config.jobs[0].phases["sync"] == ["custom-sync-only"]
    assert config.jobs[0].phases["build"] == ["build-1"]


def test_common_env_deep_merge(tmp_path):
    """common.env deep-merges with job env, with job keys taking precedence."""
    ws = tmp_path / "ws"
    ws.mkdir()
    cfg = tmp_path / "env_merge.yaml"
    cfg.write_text(
        f"""
        common:
          env:
            SHARED: "from-common"
            OVERRIDE_ME: "common-val"
          commands: ["echo 1"]
        jobs:
          - name: job-1
            checkout: "{ws.as_posix()}"
            env:
              OVERRIDE_ME: "job-val"
              JOB_ONLY: "extra"
        """,
        encoding="utf-8",
    )

    config = load_config(cfg)
    assert config.jobs[0].env == {
        "SHARED": "from-common",
        "OVERRIDE_ME": "job-val",
        "JOB_ONLY": "extra",
    }


def test_common_commands_vs_phases_exclusion(tmp_path):
    """Job with 'commands' does not inherit common.phases, and vice versa."""
    ws = tmp_path / "ws"
    ws.mkdir()

    cfg1 = tmp_path / "job_commands_over_common_phases.yaml"
    cfg1.write_text(
        f"""
        common:
          phases:
            sync: ["echo sync"]
            build: ["echo build"]
        jobs:
          - name: job-cmd
            checkout: "{ws.as_posix()}"
            commands: ["echo flat"]
        """,
        encoding="utf-8",
    )
    config1 = load_config(cfg1)
    assert config1.jobs[0].commands == ["echo flat"]
    assert config1.jobs[0].phases == {"default": ["echo flat"]}

    cfg2 = tmp_path / "job_phases_over_common_commands.yaml"
    cfg2.write_text(
        f"""
        common:
          commands: ["echo flat"]
        jobs:
          - name: job-phased
            checkout: "{ws.as_posix()}"
            phases:
              build: ["echo build"]
        """,
        encoding="utf-8",
    )
    config2 = load_config(cfg2)
    assert config2.jobs[0].phases == {"build": ["echo build"]}
    assert config2.jobs[0].commands == ["echo build"]


@pytest.mark.parametrize("forbidden_key", ["name", "checkout", "cwd", "build_it"])
def test_common_forbidden_per_job_keys_raise(tmp_path, forbidden_key):
    """common containing per-job keys raises ConfigError naming the key."""
    ws = tmp_path / "ws"
    ws.mkdir()
    val = "false" if forbidden_key == "build_it" else '"some-value"'
    cfg = tmp_path / f"forbidden_{forbidden_key}.yaml"
    cfg.write_text(
        f"""
        common:
          {forbidden_key}: {val}
          commands: ["echo 1"]
        jobs:
          - name: job-1
            checkout: "{ws.as_posix()}"
        """,
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match=forbidden_key):
        load_config(cfg)


def test_common_not_a_dict_raises(tmp_path):
    """Non-dict 'common' section raises ConfigError."""
    ws = tmp_path / "ws"
    ws.mkdir()
    cfg = tmp_path / "bad_common.yaml"
    cfg.write_text(
        f"""
        common:
          - "not-a-dict"
        jobs:
          - name: job-1
            checkout: "{ws.as_posix()}"
            commands: ["echo 1"]
        """,
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="'common' section must be a dictionary"):
        load_config(cfg)


def test_common_env_var_expansion(tmp_path, monkeypatch):
    """${VAR} inside 'common' is expanded into inherited job values."""
    monkeypatch.setenv("LBS_COMMON_FLAG", "--release-mode")
    ws = tmp_path / "ws"
    ws.mkdir()
    cfg = tmp_path / "common_var.yaml"
    cfg.write_text(
        f"""
        common:
          commands:
            - "python build.py ${{LBS_COMMON_FLAG}}"
        jobs:
          - name: job-1
            checkout: "{ws.as_posix()}"
        """,
        encoding="utf-8",
    )

    config = load_config(cfg)
    assert config.jobs[0].commands == ["python build.py --release-mode"]


def test_common_deep_copy_isolation(tmp_path):
    """Two jobs inheriting from 'common' do not share mutable list or dict objects."""
    ws_a = tmp_path / "a"
    ws_b = tmp_path / "b"
    ws_a.mkdir()
    ws_b.mkdir()
    cfg = tmp_path / "isolation.yaml"
    cfg.write_text(
        f"""
        common:
          resume_setup_commands:
            - "call env.bat"
          env:
            MODE: "debug"
          phases:
            build:
              - "echo build"
        jobs:
          - name: job-a
            checkout: "{ws_a.as_posix()}"
          - name: job-b
            checkout: "{ws_b.as_posix()}"
        """,
        encoding="utf-8",
    )

    config = load_config(cfg)
    config.jobs[0].phases["build"].append("mutated")
    config.jobs[0].resume_setup_commands.append("mutated")
    config.jobs[0].env["MODE"] = "mutated"

    assert config.jobs[1].phases["build"] == ["echo build"]
    assert config.jobs[1].resume_setup_commands == ["call env.bat"]
    assert config.jobs[1].env["MODE"] == "debug"


def test_common_and_checkout_equivalence_with_legacy(tmp_path):
    """Old-style and common+checkout profiles yield equal jobs and config hash."""
    from lbs.runner import compute_config_hash

    ws_a = tmp_path / "a"
    ws_b = tmp_path / "b"
    ws_a.mkdir()
    ws_b.mkdir()

    old_cfg = tmp_path / "old.yaml"
    old_cfg.write_text(
        f"""
        settings:
          log_dir: "./logs"
          stop_on_failure: true
        jobs:
          - name: job-a
            cwd: "{ws_a.as_posix()}"
            build_it: false
            resume_setup_commands:
              - "call env.bat"
            phases:
              sync:
                - "call env.bat"
                - "call sync"
              build:
                - "call env.bat"
                - "call build --debug"
          - name: job-b
            cwd: "{ws_b.as_posix()}"
            build_it: false
            resume_setup_commands:
              - "call env.bat"
            phases:
              sync:
                - "call env.bat"
                - "call sync"
              build:
                - "call env.bat"
                - "call build --release"
        """,
        encoding="utf-8",
    )

    new_cfg = tmp_path / "new.yaml"
    new_cfg.write_text(
        f"""
        settings:
          log_dir: "./logs"
          stop_on_failure: true
        common:
          resume_setup_commands:
            - "call env.bat"
          phases:
            sync:
              - "call env.bat"
              - "call sync"
            build:
              - "call env.bat"
              - "call build --debug"
        jobs:
          - name: job-a
            build_it: false
            checkout: "{ws_a.as_posix()}"
          - name: job-b
            build_it: false
            checkout: "{ws_b.as_posix()}"
            phases:
              build:
                - "call env.bat"
                - "call build --release"
        """,
        encoding="utf-8",
    )

    old = load_config(old_cfg)
    new = load_config(new_cfg)
    assert old.jobs == new.jobs
    assert old.settings == new.settings
    assert compute_config_hash(old) == compute_config_hash(new)






