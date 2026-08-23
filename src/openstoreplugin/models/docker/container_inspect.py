"""Pydantic models representing the JSON output of `docker inspect` for containers."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from datetime import datetime  # noqa: TC003


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


class ContainerState(BaseModel):
    status: Literal["created", "running", "paused", "restarting", "removing", "dead", "exited"] = Field(
        alias="Status", description="Container status"
    )
    running: bool = Field(alias="Running")
    paused: bool = Field(alias="Paused")
    restarting: bool = Field(alias="Restarting")
    oom_killed: bool = Field(alias="OOMKilled", description="Whether the container was killed by the OOM killer")
    dead: bool = Field(alias="Dead")
    pid: int = Field(alias="Pid", description="PID of the container process on the host (0 when stopped)")
    exit_code: int = Field(alias="ExitCode")
    error: str = Field(alias="Error", description="Error message if the container failed to start")
    started_at: datetime = Field(alias="StartedAt")
    finished_at: datetime = Field(alias="FinishedAt")
    health: HealthState | None = Field(None, alias="Health")


class HealthState(BaseModel):
    status: Literal["healthy", "unhealthy", "starting", "none"] = Field(alias="Status", description="Health status")
    failing_streak: int = Field(alias="FailingStreak")
    log: list[HealthLogEntry] | None = Field(None, alias="Log")


class HealthLogEntry(BaseModel):
    start: datetime = Field(alias="Start")
    end: datetime = Field(alias="End")
    exit_code: int = Field(alias="ExitCode")
    output: str = Field(alias="Output")


# ---------------------------------------------------------------------------
# Config (image-level config carried into the container)
# ---------------------------------------------------------------------------


class ContainerConfig(BaseModel):
    hostname: str = Field(alias="Hostname")
    domainname: str = Field(alias="Domainname")
    user: str = Field(alias="User", description="Username or UID[:GID]")
    attach_stdin: bool = Field(alias="AttachStdin")
    attach_stdout: bool = Field(alias="AttachStdout")
    attach_stderr: bool = Field(alias="AttachStderr")
    exposed_ports: dict[str, dict] | None = Field(
        None,
        alias="ExposedPorts",
        description="Set of ports exposed by the image, e.g. {'80/tcp': {}}",
    )
    tty: bool = Field(alias="Tty")
    open_stdin: bool = Field(alias="OpenStdin")
    stdin_once: bool = Field(alias="StdinOnce")
    env: list[str] | None = Field(None, alias="Env", description="Environment variables as KEY=VALUE strings")
    cmd: list[str] | None = Field(None, alias="Cmd")
    healthcheck: HealthCheckConfig | None = Field(None, alias="Healthcheck")
    args_escaped: bool | None = Field(None, alias="ArgsEscaped")
    image: str = Field(alias="Image", description="Image name/digest used to create the container")
    volumes: dict[str, dict] | None = Field(None, alias="Volumes", description="Volumes defined by the image")
    working_dir: str = Field(alias="WorkingDir")
    entrypoint: list[str] | None = Field(None, alias="Entrypoint")
    on_build: list[str] | None = Field(None, alias="OnBuild")
    labels: dict[str, str] | None = Field(None, alias="Labels")
    stop_signal: str | None = Field(None, alias="StopSignal")
    stop_timeout: int | None = Field(None, alias="StopTimeout", description="Timeout in seconds before SIGKILL")
    shell: list[str] | None = Field(None, alias="Shell")


class HealthCheckConfig(BaseModel):
    test: list[str] = Field(alias="Test", description="['NONE'|'CMD'|'CMD-SHELL', ...]")
    interval: int | None = Field(None, alias="Interval", description="Nanoseconds between checks")
    timeout: int | None = Field(None, alias="Timeout", description="Nanoseconds before a check times out")
    retries: int | None = Field(None, alias="Retries")
    start_period: int | None = Field(
        None, alias="StartPeriod", description="Nanoseconds to wait before counting failures"
    )


# ---------------------------------------------------------------------------
# HostConfig
# ---------------------------------------------------------------------------


class LogConfig(BaseModel):
    type: str = Field(alias="Type", description="Log driver name (json-file, syslog, journald, …)")
    config: dict[str, str] = Field(alias="Config", description="Driver-specific options")


class RestartPolicy(BaseModel):
    name: str = Field(alias="Name", description="no | always | unless-stopped | on-failure")
    maximum_retry_count: int = Field(alias="MaximumRetryCount")


class PortBinding(BaseModel):
    host_ip: str = Field(alias="HostIp")
    host_port: str = Field(alias="HostPort")


class DeviceMapping(BaseModel):
    path_on_host: str = Field(alias="PathOnHost")
    path_in_container: str = Field(alias="PathInContainer")
    cgroup_permissions: str = Field(alias="CgroupPermissions", description="r, w, m or any combination")


class Ulimit(BaseModel):
    name: str = Field(alias="Name")
    soft: int = Field(alias="Soft")
    hard: int = Field(alias="Hard")


class HostConfig(BaseModel):
    binds: list[str] | None = Field(
        None, alias="Binds", description="Volume bind-mount strings (host:container[:options])"
    )
    container_id_file: str = Field("", alias="ContainerIDFile")
    log_config: LogConfig = Field(alias="LogConfig")
    network_mode: str = Field(
        alias="NetworkMode", description="bridge | host | none | container:<name> | <network-name>"
    )
    port_bindings: dict[str, list[PortBinding] | None] | None = Field(
        None,
        alias="PortBindings",
        description="Map of container port/proto -> list of host bindings",
    )
    restart_policy: RestartPolicy = Field(alias="RestartPolicy")
    auto_remove: bool = Field(alias="AutoRemove")
    volume_driver: str = Field("", alias="VolumeDriver")
    volumes_from: list[str] | None = Field(None, alias="VolumesFrom")
    # Resource constraints
    cpu_shares: int = Field(0, alias="CpuShares", description="Relative CPU weight")
    cpu_period: int = Field(0, alias="CpuPeriod", description="CPU CFS period in microseconds")
    cpu_quota: int = Field(0, alias="CpuQuota", description="CPU CFS quota in microseconds")
    cpu_realtime_period: int = Field(0, alias="CpuRealtimePeriod")
    cpu_realtime_runtime: int = Field(0, alias="CpuRealtimeRuntime")
    cpuset_cpus: str = Field("", alias="CpusetCpus", description="CPUs in which to allow execution (0-3, 0,1)")
    cpuset_mems: str = Field("", alias="CpusetMems", description="Memory nodes (NUMA) to allow (0-3, 0,1)")
    nano_cpus: int = Field(0, alias="NanoCpus", description="CPU quota in units of 1e-9 CPUs")
    memory: int = Field(0, alias="Memory", description="Memory limit in bytes (0 = unlimited)")
    memory_swap: int = Field(0, alias="MemorySwap", description="Total memory limit (memory + swap); -1 = unlimited")
    memory_reservation: int = Field(0, alias="MemoryReservation", description="Soft memory limit in bytes")
    kernel_memory: int = Field(0, alias="KernelMemory")
    memory_swappiness: int | None = Field(None, alias="MemorySwappiness", description="Swappiness 0-100; -1 = default")
    oom_kill_disable: bool | None = Field(None, alias="OomKillDisable")
    # Capabilities
    cap_add: list[str] | None = Field(None, alias="CapAdd")
    cap_drop: list[str] | None = Field(None, alias="CapDrop")
    # Devices
    devices: list[DeviceMapping] | None = Field(None, alias="Devices")
    device_cgroup_rules: list[str] | None = Field(None, alias="DeviceCgroupRules")
    # DNS
    dns: list[str] | None = Field(None, alias="Dns")
    dns_options: list[str] | None = Field(None, alias="DnsOptions")
    dns_search: list[str] | None = Field(None, alias="DnsSearch")
    # Extra hosts
    extra_hosts: list[str] | None = Field(
        None, alias="ExtraHosts", description="Additional /etc/hosts entries (host:ip)"
    )
    # Security
    security_opt: list[str] | None = Field(None, alias="SecurityOpt")
    privileged: bool = Field(alias="Privileged")
    readonly_rootfs: bool = Field(alias="ReadonlyRootfs")
    # Limits
    ulimits: list[Ulimit] | None = Field(None, alias="Ulimits")
    # Sysctls
    sysctls: dict[str, str] | None = Field(None, alias="Sysctls")
    # Runtime
    runtime: str = Field("runc", alias="Runtime")
    # IPC / PID / UTS namespaces
    ipc_mode: str = Field(alias="IpcMode")
    pid_mode: str = Field("", alias="PidMode")
    uts_mode: str = Field("", alias="UTSMode")
    userns_mode: str = Field("", alias="UsernsMode")
    # Shm
    shm_size: int = Field(alias="ShmSize", description="Size of /dev/shm in bytes")
    # cgroup
    cgroup_parent: str = Field("", alias="CgroupParent")
    # Links (legacy)  # noqa: ERA001
    links: list[str] | None = Field(None, alias="Links")
    # tmpfs
    tmpfs: dict[str, str] | None = Field(None, alias="Tmpfs")
    # Console
    console_size: list[int] | None = Field(None, alias="ConsoleSize", description="[rows, cols]")
    # IO
    blkio_weight: int = Field(0, alias="BlkioWeight")
    blkio_weight_device: list[dict[str, Any]] | None = Field(None, alias="BlkioWeightDevice")
    blkio_device_read_bps: list[dict[str, Any]] | None = Field(None, alias="BlkioDeviceReadBps")
    blkio_device_write_bps: list[dict[str, Any]] | None = Field(None, alias="BlkioDeviceWriteBps")
    blkio_device_read_iops: list[dict[str, Any]] | None = Field(None, alias="BlkioDeviceReadIOps")
    blkio_device_write_iops: list[dict[str, Any]] | None = Field(None, alias="BlkioDeviceWriteIOps")
    # Publishing
    publish_all_ports: bool = Field(alias="PublishAllPorts")
    # Annotations / labels
    annotations: dict[str, str] | None = Field(None, alias="Annotations")
    # Masking / readonly paths
    masked_paths: list[str] | None = Field(None, alias="MaskedPaths")
    readonly_paths: list[str] | None = Field(None, alias="ReadonlyPaths")


# ---------------------------------------------------------------------------
# Graph driver
# ---------------------------------------------------------------------------


class GraphDriverData(BaseModel):
    name: str = Field(alias="Name", description="Storage driver name (overlay2, aufs, …)")
    data: dict[str, str] | None = Field(None, alias="Data")


# ---------------------------------------------------------------------------
# Mounts
# ---------------------------------------------------------------------------


class MountPoint(BaseModel):
    type: str = Field(alias="Type", description="bind | volume | tmpfs | npipe")
    name: str | None = Field(None, alias="Name", description="Volume name (only for named volumes)")
    source: str = Field(alias="Source", description="Source path on the host")
    destination: str = Field(alias="Destination", description="Mount path inside the container")
    driver: str | None = Field(None, alias="Driver")
    mode: str = Field(alias="Mode", description="Mount options (ro, rw, …)")
    rw: bool = Field(alias="RW", description="Whether the mount is read-write")
    propagation: str = Field(alias="Propagation")


# ---------------------------------------------------------------------------
# NetworkSettings
# ---------------------------------------------------------------------------


class PortDetail(BaseModel):
    host_ip: str = Field(alias="HostIp")
    host_port: str = Field(alias="HostPort")


class EndpointIPAMConfig(BaseModel):
    ipv4_address: str | None = Field(None, alias="IPv4Address")
    ipv6_address: str | None = Field(None, alias="IPv6Address")
    link_local_ips: list[str] | None = Field(None, alias="LinkLocalIPs")


class NetworkEndpoint(BaseModel):
    ipam_config: EndpointIPAMConfig | None = Field(None, alias="IPAMConfig")
    links: list[str] | None = Field(None, alias="Links")
    aliases: list[str] | None = Field(None, alias="Aliases")
    network_id: str = Field("", alias="NetworkID")
    endpoint_id: str = Field("", alias="EndpointID")
    gateway: str = Field("", alias="Gateway")
    ip_address: str = Field("", alias="IPAddress")
    ip_prefix_len: int = Field(0, alias="IPPrefixLen")
    ipv6_gateway: str = Field("", alias="IPv6Gateway")
    global_ipv6_address: str = Field("", alias="GlobalIPv6Address")
    global_ipv6_prefix_len: int = Field(0, alias="GlobalIPv6PrefixLen")
    mac_address: str = Field("", alias="MacAddress")
    driver_opts: dict[str, str] | None = Field(None, alias="DriverOpts")


class NetworkSettings(BaseModel):
    bridge: str = Field("", alias="Bridge")
    sandbox_id: str = Field("", alias="SandboxID")
    hairpin_mode: bool = Field(alias="HairpinMode")
    link_local_ipv6_address: str = Field("", alias="LinkLocalIPv6Address")
    link_local_ipv6_prefix_len: int = Field(0, alias="LinkLocalIPv6PrefixLen")
    ports: dict[str, list[PortDetail] | None] | None = Field(
        None,
        alias="Ports",
        description="Published ports mapped to host bindings. Key is '<port>/<proto>'",
    )
    sandbox_key: str = Field("", alias="SandboxKey")
    secondary_ip_addresses: list[Any] | None = Field(None, alias="SecondaryIPAddresses")
    secondary_ipv6_addresses: list[Any] | None = Field(None, alias="SecondaryIPv6Addresses")
    endpoint_id: str = Field("", alias="EndpointID")
    gateway: str = Field("", alias="Gateway")
    global_ipv6_address: str = Field("", alias="GlobalIPv6Address")
    global_ipv6_prefix_len: int = Field(0, alias="GlobalIPv6PrefixLen")
    ip_address: str = Field("", alias="IPAddress")
    ip_prefix_len: int = Field(0, alias="IPPrefixLen")
    ipv6_gateway: str = Field("", alias="IPv6Gateway")
    mac_address: str = Field("", alias="MacAddress")
    networks: dict[str, NetworkEndpoint] = Field(
        default_factory=dict,
        alias="Networks",
        description="Per-network endpoint details, keyed by network name",
    )


# ---------------------------------------------------------------------------
# Top-level container inspect object
# ---------------------------------------------------------------------------


class DockerContainerInspect(BaseModel):
    """Represents a single element of the JSON array returned by `docker inspect <container>`."""

    id: str = Field(alias="Id", description="Full 64-character container ID")
    created: datetime = Field(alias="Created", description="Container creation timestamp (UTC)")
    path: str = Field(alias="Path", description="Entry-point executable")
    args: list[str] = Field(alias="Args", description="Arguments to the entry-point")
    state: ContainerState = Field(alias="State")
    image: str = Field(alias="Image", description="Image ID (sha256:…) used to create this container")
    resolv_conf_path: str = Field(alias="ResolvConfPath")
    hostname_path: str = Field(alias="HostnamePath")
    hosts_path: str = Field(alias="HostsPath")
    log_path: str = Field(alias="LogPath")
    name: str = Field(alias="Name", description="Container name with leading slash, e.g. /my-container")
    restart_count: int = Field(alias="RestartCount")
    driver: str = Field(alias="Driver", description="Storage driver (overlay2, …)")
    platform: str = Field(alias="Platform", description="OS platform (linux, windows)")
    mount_label: str = Field("", alias="MountLabel")
    process_label: str = Field("", alias="ProcessLabel")
    app_armor_profile: str = Field("", alias="AppArmorProfile")
    exec_ids: list[str] | None = Field(None, alias="ExecIDs")
    host_config: HostConfig = Field(alias="HostConfig")
    graph_driver: GraphDriverData = Field(alias="GraphDriver")
    size_rw: int | None = Field(None, alias="SizeRw", description="Only present when inspected with --size")
    size_root_fs: int | None = Field(None, alias="SizeRootFs", description="Only present when inspected with --size")
    mounts: list[MountPoint] = Field(alias="Mounts")
    config: ContainerConfig = Field(alias="Config")
    network_settings: NetworkSettings = Field(alias="NetworkSettings")
