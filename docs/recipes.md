# Recipes

```yaml k8s.yaml
kind: Service
metadata:
  name: web
---
kind: Deployment
metadata:
  name: web
spec:
  replicas: 2
  template:
    spec:
      containers:
        - name: app
          image: shop/app:1.0 # updated by ci
        - name: proxy
          image: nginx:1.29
```

## Set a new image

```sh
TAG=1.1 uq '(select(.kind == "Deployment") | .spec.template.spec.containers[] | select(.name == "app") | .image) = "shop/app:" + strenv(TAG)' k8s.yaml
```

```yaml
kind: Service
metadata:
  name: web
---
kind: Deployment
metadata:
  name: web
spec:
  replicas: 2
  template:
    spec:
      containers:
        - name: app
          image: shop/app:1.1 # updated by ci
        - name: proxy
          image: nginx:1.29
```

With `-i` it changes the file.

## List all images

```sh
uq -N '.. | select(has("image")) | .image' k8s.yaml
```

```yaml
shop/app:1.0
nginx:1.29
```

`-N` leaves out the `---` between documents.

## One file for each document

```sh
uq -s '.kind + "-" + .metadata.name' k8s.yaml
ls *.yml
```

```text
Deployment-web.yml
Service-web.yml
```

## Put settings for production on top

```yaml base.yaml
port: 8080
log: {level: debug, json: false}
```

```yaml prod.yaml
log: {level: warn}
```

```sh
uq '. * load("prod.yaml")' base.yaml
```

```yaml
port: 8080
log: {level: warn, json: false}
```

Any number of files works like this, the last one wins:

```sh
uq ea '. as $file ireduce ({}; . * $file)' base.yaml prod.yaml
```

```yaml
port: 8080
log: {level: warn, json: false}
```

## Fail when something is missing

`-e` exits with 1 when the result is null or false.

```sh
uq -e '.log.level' base.yaml > /dev/null && echo "there is a level"
uq -e '.log.file' base.yaml > /dev/null 2>&1 || echo "there is no file"
```

```text
there is a level
there is no file
```

## Use values in a shell script

```sh
port=$(uq '.port' base.yaml)
echo "port is $port"
```

```text
port is 8080
```

All of them at once:

```sh
eval "$(uq -o shell base.yaml)"
echo "$port $log_level"
```

```text
8080 debug
```

## Loop over a list

```yaml users.yaml
- {name: ana, team: ops, age: 31}
- {name: ben, team: dev, age: 25}
```

```sh
uq '.[].name' users.yaml | while read -r name; do echo "hello $name"; done
```

```text
hello ana
hello ben
```

## Yaml to csv

```sh
uq -o csv users.yaml
```

```csv
name,team,age
ana,ops,31
ben,dev,25
```

## Sort

```sh
uq 'sort_by(.age)' users.yaml
```

```yaml
- {name: ben, team: dev, age: 25}
- {name: ana, team: ops, age: 31}
```

```sh
uq 'sort_keys(..)' base.yaml
```

```yaml
log: {json: false, level: debug}
port: 8080
```

## Change a version in package.json

```json package.json
{
  "name": "shop",
  "version": "1.0.0"
}
```

```sh
uq -i '.version = "1.1.0"' package.json
cat package.json
```

```json
{
  "name": "shop",
  "version": "1.1.0"
}
```

## Change the front matter of a page

```md post.md
---
title: Hello
draft: true
---
# Hello
```

```sh
uq -f process '.draft = false' post.md
```

```yaml
---
title: Hello
draft: false
---
# Hello
```

## Read a secret of Kubernetes

```yaml secret.yaml
kind: Secret
data:
  password: aHVudGVyMg==
```

```sh
uq '.data | map_values(@base64d)' secret.yaml
```

```yaml
password: hunter2
```

## Keep long expressions in a file

```sh
cat > update.uq <<'END'
# comments are fine here
.port = 9090 |
del(.log.json)
END
uq --from-file update.uq base.yaml
```

```yaml
port: 9090
log: {level: debug}
```
