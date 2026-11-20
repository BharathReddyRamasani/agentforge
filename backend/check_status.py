import httpx

try:
    token = httpx.post('http://127.0.0.1:8000/api/auth/login', json={'email': 'demo@agentforge.dev', 'password': 'demo12345'}).json()['access_token']
    headers = {'Authorization': f'Bearer {token}'}
    p = httpx.get('http://127.0.0.1:8000/api/projects/4', headers=headers).json()
    wf = httpx.get('http://127.0.0.1:8000/api/projects/4/workflow', headers=headers).json()
    print('Project status:', p.get('status'), '| current_stage:', p.get('current_stage'), '| progress:', p.get('progress_pct'))
    print('Workflow status:', wf.get('status'), '| stage:', wf.get('stage'))
    
    agents = httpx.get('http://127.0.0.1:8000/api/projects/4/agents', headers=headers).json()
    if isinstance(agents, list):
        print(f'Total agent tasks: {len(agents)}')
        for t in agents:
            print(f"[{t.get('id')}] Agent: {t.get('agent_type')} | Stage: {t.get('stage')} | Task: {t.get('task_type')} | Status: {t.get('status')}")
    else:
        print('Agents response:', agents)
except Exception as e:
    print('Error:', e)
