FROM node:20-bookworm-slim AS node
WORKDIR /opt/toolchain
RUN npm install --ignore-scripts --no-audit --no-fund vite@5 @vitejs/plugin-react@4 typescript@5 react@18 react-dom@18 react-router-dom@6 lucide-react@0.469 recharts@2 @types/react@18 @types/react-dom@18 tailwindcss@3 postcss@8 autoprefixer@10
FROM mcr.microsoft.com/playwright/python:v1.55.0-noble
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /opt/toolchain/node_modules /opt/toolchain/node_modules
RUN pip install --no-cache-dir playwright==1.55.0 fastapi sqlalchemy pydantic httpx pytest uvicorn
RUN pip install --no-cache-dir numpy==2.2.6 scikit-learn==1.6.1
RUN pip install --no-cache-dir PyJWT==2.10.1 bcrypt==4.2.1
COPY browser_check.py /opt/agentforge/browser_check.py
COPY application_check.py /opt/agentforge/application_check.py
WORKDIR /tmp
USER pwuser
ENTRYPOINT ["python", "-I", "/opt/agentforge/browser_check.py"]
