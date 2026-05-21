FROM node:20.15-alpine AS deps
WORKDIR /app
COPY package.json ./
RUN npm install

FROM deps AS build
ARG VITE_OPEN_WEBUI_PORT=3002
ENV VITE_OPEN_WEBUI_PORT=${VITE_OPEN_WEBUI_PORT}
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npm run build

FROM node:20.15-alpine AS runtime
WORKDIR /app
RUN npm install -g serve@14.2.3
COPY --from=build /app/dist ./dist
USER node
EXPOSE 3000
CMD ["serve", "-s", "dist", "-l", "3000"]
