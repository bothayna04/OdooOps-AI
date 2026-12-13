FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ANSIBLE_NOCOLOR=1
WORKDIR /workspace
RUN pip install --no-cache-dir ansible-core==2.18.11 docker==7.1.0 PyYAML==6.0.2 \
 && ansible-galaxy collection install 'community.docker:>=4.0.0,<6.0.0'
COPY ansible ./ansible
COPY runner ./runner
CMD ["python", "-m", "runner.worker"]
