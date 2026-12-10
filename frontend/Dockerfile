FROM node:26-alpine AS build
ARG FRONTEND_API_URL=http://localhost:8000/api/v1
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN sed -i "s|http://localhost:8000/api/v1|${FRONTEND_API_URL}|g" src/environments/environment.production.ts \
    && npm run build

FROM nginx:alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/frontend/browser /usr/share/nginx/html
EXPOSE 80
