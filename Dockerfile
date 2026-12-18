FROM python:3.12-slim
WORKDIR /app
COPY payment_demo/ payment_demo/
RUN mkdir /app/data && chown -R 10001:10001 /app
USER 10001
EXPOSE 8080
CMD ["python", "-m", "payment_demo.server", "--host", "0.0.0.0", "--port", "8080"]
