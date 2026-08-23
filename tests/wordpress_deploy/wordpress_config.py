from openstoreplugin.models.application_config import ApplicationConfiguration, DockerConfig
from openstoreplugin.models.docker.container import DockerContainerOptions, DockerNetworkOptions, DockerVolume
from openstoreplugin.models.smarthost.authentik import ApplicationConfig, AuthentikApplicationConfig, OAuth2ProviderConfig


MYSQL_CONTAINER = DockerConfig(
    model_variables={
        "SERVICE_NAME": "{{ config.DB_HOST }}",
        "SERVICE_ROOT_DIR": "{{ config.APP_ROOT_DIR }}/db",
    },
    container_options=DockerContainerOptions(
        name="{{ config.SERVICE_NAME }}",
        hostname="{{ config.SERVICE_NAME }}",
        image="mysql:latest",
        environment={
            "MYSQL_ROOT_PASSWORD": "{{ config.DB_PASSWORD }}",
            "MYSQL_DATABASE": "{{ config.DB_NAME }}",
            "MYSQL_USER": "{{ config.DB_USER }}",
            "MYSQL_PASSWORD": "{{ config.DB_PASSWORD }}",
        },
        volumes=[
            DockerVolume(
                host_path="{{ config.SERVICE_ROOT_DIR }}",
                container_path="/var/lib/mysql",
                removable_globs=True,
            )
        ],
        network="proxy",
    ),
    network_options=DockerNetworkOptions(
        name="proxy",
        ipam={"pool_configs": [{"subnet": "172.28.0.0/16"}]},
    ),
)

WP_CONTAINER = DockerConfig(
    model_variables={
        "SERVICE_ROOT_DIR": "{{ config.APP_ROOT_DIR }}/data",
    },
    container_options=DockerContainerOptions(
        name="{{ config.SERVICE_NAME }}",
        hostname="{{ config.SERVICE_NAME }}",
        image="wordpress:latest",
        environment={
            "WORDPRESS_DB_HOST": "{{ config.DB_HOST }}",
            "WORDPRESS_DB_USER": "{{ config.DB_USER }}",
            "WORDPRESS_DB_PASSWORD": "{{ config.DB_PASSWORD }}",
            "WORDPRESS_DB_NAME": "{{ config.DB_NAME }}",
        },
        volumes=[
            DockerVolume(
                host_path="{{ config.SERVICE_ROOT_DIR }}",
                container_path="/var/www/html",
                removable_globs=True,
            )
        ],
        network="proxy",
        labels={
            "traefik.enable": "true",
            "traefik.http.routers.testwordpress.rule": "Host(`{{ config.SERVICE_NAME }}.{{ config.SERVER_BASE_DOMAIN }}`)",
            "traefik.http.routers.testwordpress.entrypoints": "websecure",
            "traefik.http.services.testwordpress.loadbalancer.server.port": "80",
            "traefik.http.routers.testwordpress.tls": "true",
            "traefik.http.routers.testwordpress.tls.certresolver": "myresolver",
        },
    ),
)


WORDPRESS_CONFIG = ApplicationConfiguration(
    model_variables={
        "SERVICE_NAME": "wordpress-test",
        "APP_ROOT_DIR": "{{ config.VOLUMES_ROOT_DIR }}/wordpress",
        "DB_HOST": "wordpress-test-db",
        "DB_NAME": "wordpress",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
    },
    version="latest",
    docker_configs=[MYSQL_CONTAINER, WP_CONTAINER],
    authentik_config=AuthentikApplicationConfig(
        application=ApplicationConfig(
            slug="wordpress-test",
            name="WordPress Test",
            provider=None,
        ),
        provider=OAuth2ProviderConfig(
            name="wordpress-test",
            authorization_flow="00000000-0000-0000-0000-000000000001",
            invalidation_flow="00000000-0000-0000-0000-000000000002",
            redirect_uris=[{"matching_mode": "regex", "url": "https://wordpress-test.example.com/.*"}],
        ),
    ),
)