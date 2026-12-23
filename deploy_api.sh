#!/bin/bash

# Usage: ./deploy_api.sh <version>
# <version> is an image tag, normally the short commit hash of the build.
if [ -z "$1" ]; then
  echo "Usage: $0 <version>" >&2
  exit 1
fi

IMAGE_NAME="sebsteinig/climatearchive-api:$1"

# Directory where model data is stored
LOCAL_DATA_DIR="/home/ubuntu/model_data"

# Pull first, so the running API is only replaced if the new version exists
echo "Pulling ${IMAGE_NAME}..."
sudo docker pull ${IMAGE_NAME} || exit 1

echo "Stopping any existing containers..."
sudo docker stop climate-archive-api || true
echo "Removing any existing containers..."
sudo docker rm climate-archive-api || true

echo "Starting the container..."
sudo docker run -d --name climate-archive-api \
  --restart always \
  -p 127.0.0.1:4000:4000 \
  -v "${LOCAL_DATA_DIR}:/data" \
  -e NETCDF_CACHE_SIZE=200 \
  -e NETCDF_CACHE_TTL=2592000 \
  -e API_DEBUG=false \
  --memory="6g" \
  --memory-reservation="2g" \
  --health-cmd="curl -f http://localhost:4000/health || exit 1" \
  --health-interval=30s \
  --health-timeout=10s \
  --health-retries=3 \
  --health-start-period=10s \
  ${IMAGE_NAME}

echo "Deployment complete. Container is running in the background."
echo "To view logs: sudo docker logs -f climate-archive-api"
echo "To check container health: sudo docker inspect --format='{{.State.Health.Status}}' climate-archive-api"
echo "To see health check details: sudo docker inspect --format='{{json .State.Health}}' climate-archive-api | jq"
