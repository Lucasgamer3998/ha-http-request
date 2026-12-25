# HTTP Request for Home Assistant

Adds the action **`http_request.send`**, which lets automations and scripts send HTTP requests
(GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS) to other devices and services and use the response.

## Installation via HACS

1. HACS → ⋮ (top right) → **Custom repositories**
2. Repository: `https://github.com/Lucasgamer3998/ha-http-request`, type **Integration** → Add
3. Search for **HTTP Request** in HACS → **Download**
4. Restart Home Assistant
5. **Settings → Devices & services → Add integration → HTTP Request** → Submit

### Manual install
Copy `custom_components/http_request` to `/config/custom_components/http_request`, restart, and do step 5.

## Usage

In an automation: **Add action → By type → HTTP Request → Send HTTP request**
(in Danish: *Tilføj handling → Efter type → HTTP Request → Send HTTP-forespørgsel*).

| Field | Description |
|---|---|
| `url` (required) | Address, e.g. `http://192.168.1.50/relay` |
| `method` | `GET` (default), `POST`, `PUT`, `PATCH`, `DELETE`, `HEAD`, `OPTIONS` |
| `headers` | Mapping, e.g. `Authorization: Bearer abc` |
| `params` | Query parameters, added as `?key=value` |
| `body` | Object/list → sent as JSON. Text → sent as-is |
| `content_type` | Overrides `Content-Type` (e.g. `application/x-www-form-urlencoded`) |
| `username` / `password` | Basic auth |
| `timeout` | Seconds (default 10) |
| `verify_ssl` | Turn off for self-signed certificates |
| `fail_on_error` | Stop the automation if the status is 400 or higher |

Templates work in every field (`{{ states('sensor.temp') }}`).

### Response
With `response_variable` you get:

```yaml
status: 200
ok: true
reason: OK
url: http://...
headers: {...}
content: "raw text"
json: {...}   # parsed JSON, or null
```

An event `http_request_response` is also fired after every request, failed ones included
(with method, url, status, ok, reason, category, content, error).

## See the status code (200, 404, ...)

The integration adds the sensor **`sensor.http_request_last_status`**
("Last HTTP status" / "Seneste HTTP-status"). It shows the status code of the latest request:

| State | Meaning | Icon |
|---|---|---|
| `200`–`299` | Success | ✅ `mdi:check-circle` |
| `300`–`399` | Redirect | ➡️ `mdi:arrow-right-circle` |
| `400`–`499` | Client error (e.g. `404` not found, `401` unauthorized) | ⚠️ `mdi:alert-circle` |
| `500`–`599` | Server error | `mdi:server-network-off` |
| `timeout` | No answer within the timeout | `mdi:timer-alert` |
| `connection_error` | Could not connect (wrong IP, device off, ...) | `mdi:lan-disconnect` |

Attributes: `ok`, `category` (`success`, `redirect`, `client_error`, `server_error`, `timeout`,
`connection_error`), `reason` (e.g. `Not Found`), `method`, `url`, `error`, `last_request`.

Put it on a dashboard, or react to it:

```yaml
# Notify when a request fails
triggers:
  - trigger: state
    entity_id: sensor.http_request_last_status
conditions:
  - condition: template
    value_template: "{{ not state_attr('sensor.http_request_last_status', 'ok') }}"
actions:
  - action: notify.mobile_app_min_iphone
    data:
      message: >
        HTTP-fejl {{ states('sensor.http_request_last_status') }}
        ({{ state_attr('sensor.http_request_last_status', 'reason') or state_attr('sensor.http_request_last_status', 'error') }})
        fra {{ state_attr('sensor.http_request_last_status', 'url') }}
```

Inside the same automation you can also check the code straight from the response:

```yaml
- action: http_request.send
  data:
    url: http://192.168.1.50/api
  response_variable: svar
- if:
    - condition: template
      value_template: "{{ svar.status == 404 }}"
  then:
    - action: notify.mobile_app_min_iphone
      data:
        message: "Ikke fundet (404)"
```

## Examples

```yaml
# Simple GET
- action: http_request.send
  data:
    url: http://192.168.1.50/relay?state=on
```

```yaml
# POST JSON with a token and use the answer
- action: http_request.send
  data:
    url: https://api.example.com/v1/lights
    method: POST
    headers:
      Authorization: "Bearer {{ states('input_text.api_token') }}"
    body:
      room: stue
      brightness: "{{ state_attr('light.stue', 'brightness') }}"
    fail_on_error: true
  response_variable: svar
- action: notify.mobile_app_min_iphone
  data:
    message: "Server svarede {{ svar.status }}: {{ svar.json.message | default(svar.content) }}"
```

```yaml
# Form data
- action: http_request.send
  data:
    url: http://192.168.1.60/cmd
    method: POST
    content_type: application/x-www-form-urlencoded
    body: "power=on&level=3"
```

## Development

```bash
pip install -r requirements_test.txt
pytest
```
