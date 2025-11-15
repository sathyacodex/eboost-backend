# Pull official Python 3.11 base image
FROM python:3.11 

WORKDIR /app

RUN pip install --upgrade pip wheel setuptools

# Copy requirements file
COPY ./requirements.txt /app

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy app's code
COPY . /app

# Set the entry point script
CMD ["/bin/bash", "entrypoint.sh"]
