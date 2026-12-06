FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home yarscout
COPY bot ./bot
COPY core ./core
COPY webapp ./webapp
USER yarscout
EXPOSE 5055
CMD ["python", "-m", "bot.main"]
