FROM node:22.11.0-alpine3.20
RUN mkdir -p /opt/app
WORKDIR /opt/app
COPY ./package.json .
RUN npm install
COPY ./ .
EXPOSE 9000
CMD [ "npm", "start"]