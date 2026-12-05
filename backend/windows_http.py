"""Use Windows' native PowerShell HTTP client for the authenticated Groq API.
Credentials travel through stdin, never through command line arguments.
"""
import base64
import io
import json
import os
import subprocess
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

_PS = r'''
$ErrorActionPreference = 'Stop'
try {
    $req = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $headers = @{ Authorization = [string]$req.authorization }
    $body = [Convert]::FromBase64String([string]$req.body)
    $response = Invoke-WebRequest -UseBasicParsing -Uri ([string]$req.url) -Method Post -Headers $headers -ContentType 'application/json' -Body $body -MaximumRedirection 0 -TimeoutSec ([int]$req.timeout) -ErrorAction Stop
    $bytes = $response.RawContentStream.ToArray()
    $out = @{status = [int]$response.StatusCode; body = [Convert]::ToBase64String($bytes); request_id = [string]$response.Headers['x-request-id']}
} catch {
    $response = $_.Exception.Response
    if ($null -eq $response) { [Console]::Out.Write('{"transport_error":true}'); exit 0 }
    $buffer = New-Object System.IO.MemoryStream
    try { $stream = $response.GetResponseStream(); if ($null -ne $stream) { $stream.CopyTo($buffer); $stream.Dispose() } } catch {}
    $out = @{status = [int]$response.StatusCode; body = [Convert]::ToBase64String($buffer.ToArray()); request_id = [string]$response.Headers['x-request-id']}
    $buffer.Dispose()
}
[Console]::Out.Write(($out | ConvertTo-Json -Compress))
'''


def open_groq(request, timeout=9.0):
    url = request.full_url
    if url != 'https://api.groq.com/openai/v1/chat/completions' or request.get_method() != 'POST':
        raise ValueError('Windows transport is restricted to the official Groq POST endpoint')
    authorization = request.get_header('Authorization', '')
    if not authorization.startswith('Bearer '):
        raise ValueError('Groq API key is missing')
    payload = json.dumps({'url': url, 'authorization': authorization,
                          'body': base64.b64encode(request.data).decode('ascii'),
                          'timeout': max(1, int(timeout))}).encode('ascii')
    executable = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    try:
        result = subprocess.run([executable, '-NoProfile', '-NonInteractive', '-Command', _PS],
                                input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=timeout, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), check=False)
    except subprocess.TimeoutExpired:
        raise TimeoutError('Groq request timed out') from None
    if result.returncode:
        raise URLError('Windows HTTP client failed')
    try:
        envelope = json.loads(result.stdout.decode('utf-8-sig'))
        if envelope.get('transport_error'):
            raise URLError('Windows HTTP connection failed')
        status = int(envelope['status'])
        body = base64.b64decode(envelope['body'], validate=True)
        headers = {'x-request-id': envelope.get('request_id') or '(none)'}
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise URLError('Invalid Windows HTTP response') from exc
    response = io.BytesIO(body)
    if not 200 <= status < 300:
        raise HTTPError(url, status, 'Groq HTTP error', headers, response)
    response.status = status
    response.headers = headers
    return response
