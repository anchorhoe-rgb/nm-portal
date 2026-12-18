FROM python:3.13-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libreoffice-writer libreoffice-calc \
        fonts-noto-cjk fonts-ipafont fonts-liberation \
        fonts-crosextra-carlito fonts-texgyre \
    && rm -rf /var/lib/apt/lists/*

# Stand-ins for the Microsoft Office fonts the templates ask for.
COPY docker/60-office-fonts.conf /etc/fonts/conf.d/60-office-fonts.conf
RUN fc-cache -f

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

ENV PYTHONUNBUFFERED=1
CMD ["gunicorn", "portal.wsgi:application", "--bind", "0.0.0.0:8000"]
