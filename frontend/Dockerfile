FROM node:16-alpine AS build

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .

ARG REACT_APP_API_URL
ARG REACT_APP_STUDY
ENV REACT_APP_API_URL=$REACT_APP_API_URL
ENV REACT_APP_STUDY=$REACT_APP_STUDY

RUN test -n "$REACT_APP_API_URL" && npm run build

FROM nginx:alpine

COPY --from=build /app/build /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 8080

CMD ["nginx", "-g", "daemon off;"]
