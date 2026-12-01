# Financial dashboard deployment

This Compose file defines only the financial dashboard service. It preserves the current server deployment: host networking and `/home/gal101/financial-dashboard` mounted at `/financial-dashboard`. The application files and data in that directory remain in use; the repository checkout is not yet the live code directory.

## Migration from the combined Hermes project

The running container was created by the combined Compose project in `/home/gal101/hermes-server`. Simply starting this Compose project while the old `financial-dashboard` container exists can produce a container-name conflict. Do not use `docker compose down`, `--remove-orphans`, or `-v` on the old project: it may also manage Hermes and other resources. Inspect the running container's Compose labels and plan the handover before removing or recreating it. Preserve `/home/gal101/financial-dashboard` and its data throughout. The migration has not yet been performed.

After migration, from this directory, `docker compose up -d --no-deps financial-dashboard` applies configuration changes. This existing setup installs dependencies on container startup and uses the separately deployed host directory; changing to run from the workspace checkout requires a separate data and deployment review.
