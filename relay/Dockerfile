FROM node:22-slim
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts
COPY src ./src
COPY migrations ./migrations
ENV PORT=8080
EXPOSE 8080
USER node
CMD ["node", "--experimental-transform-types", "src/main.ts"]
