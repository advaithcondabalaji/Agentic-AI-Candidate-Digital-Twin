import json
import os
from dotenv import load_dotenv
import openai
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

load_dotenv()

client = openai.OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.getenv("GROQ_API_KEY")
)

app = FastAPI()
templates = Jinja2Templates(directory="templates")

# --- CORE LOGIC ---

def load_candidates():
    file_path = os.path.join("data", "candidates.json")
    with open(file_path, "r") as file:
        return json.load(file)

def find_candidate_by_id(cand_id, all_candidates):
    for candidate in all_candidates:
        if candidate["id"] == int(cand_id):
            return candidate
    return None

def calculate_candidate_difference(candidate_a, candidate_b):
    total_difference = 0
    skills_a = candidate_a["skills"]
    skills_b = candidate_b["skills"]
    for skill in skills_a:
        if skill in skills_b:
            total_difference += abs(skills_a[skill] - skills_b[skill])
    total_difference += abs(candidate_a["communication"] - candidate_b["communication"])
    return total_difference

def get_ranked_matches(target_cand, all_candidates):
    ranked_results = []
    for candidate in all_candidates:
        if candidate["id"] == target_cand["id"]:
            continue
        point_gap = calculate_candidate_difference(target_cand, candidate)
        ranked_results.append({
            "id": candidate["id"],
            "name": candidate["name"],
            "role": candidate["role"],
            "point_gap": point_gap,
            "experience_years": candidate["experience_years"],
            "availability": candidate["availability"]
        })
    ranked_results.sort(key=lambda x: x["point_gap"])
    return ranked_results

async def get_ai_insight(target, match, gaps):
    prompt = f"""
    You are an expert HR Talent Manager. Compare these two candidates.
    Candidate A: {target['name']}, Role: {target['role']}.
    Candidate B: {match['name']}, Role: {match['role']}.
    Skill Gaps (point difference): {gaps}.
    Write a 2-sentence professional insight on why they are (or are not) a good match.
    Keep it analytical and focused on their skills.
    """
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content

async def get_hiring_roadmap(candidate):
    prompt = f"""
    You are an HR Hiring Specialist. Create a 3-step onboarding/hiring roadmap for {candidate['name']} (Role: {candidate['role']}).
    Their availability is: {candidate['availability']}.
    Give me:
    1. A clear next hiring step based on their availability.
    2. A brief, professional piece of advice for onboarding this specific candidate.
    3. A short, creative 'hiring fun fact' about their profile.
    Keep it concise and actionable.
    """
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content

# --- WEB ROUTES ---

@app.get("/", response_class=HTMLResponse)
def screen_1_candidate_list(request: Request):
    candidates_list = load_candidates()
    return templates.TemplateResponse(request, "index.html", {"request": request, "candidates": candidates_list})

@app.get("/candidate/{candidate_id}", response_class=HTMLResponse)
def screen_2_profile(request: Request, candidate_id: int):
    candidates_list = load_candidates()
    candidate = find_candidate_by_id(candidate_id, candidates_list)
    return templates.TemplateResponse(request, "profile.html", {"request": request, "candidate": candidate})

@app.get("/search/{candidate_id}", response_class=HTMLResponse)
def screen_3_search(request: Request, candidate_id: int):
    candidates_list = load_candidates()
    target_cand = find_candidate_by_id(candidate_id, candidates_list)
    matches = get_ranked_matches(target_cand, candidates_list)
    return templates.TemplateResponse(request, "search.html", {"request": request, "target": target_cand, "matches": matches})

@app.get("/explanation/{target_id}/{match_id}", response_class=HTMLResponse)
async def screen_4_explanation(request: Request, target_id: int, match_id: int):
    candidates_list = load_candidates()
    target_cand = find_candidate_by_id(target_id, candidates_list)
    matched_cand = find_candidate_by_id(match_id, candidates_list)
    
    gaps = {}
    skills_a = target_cand["skills"]
    skills_b = matched_cand["skills"]
    for skill in skills_a:
        gaps[skill] = abs(skills_a[skill] - skills_b.get(skill, 0))

    ai_insight = await get_ai_insight(target_cand, matched_cand, gaps)
    
    return templates.TemplateResponse(request, "explanation.html", {
        "request": request,
        "target": target_cand, 
        "match": matched_cand,
        "gaps": gaps,
        "ai_insight": ai_insight
    })

@app.get("/loading/{candidate_id}", response_class=HTMLResponse)
def loading_page(request: Request, candidate_id: int):
    return templates.TemplateResponse(request, "loading.html", {"request": request, "candidate_id": candidate_id})

@app.get("/finalize/{target_id}/{selected_id}", response_class=HTMLResponse)
async def finalize_hiring(request: Request, target_id: int, selected_id: int):
    candidates_list = load_candidates()
    selected_cand = find_candidate_by_id(selected_id, candidates_list)
    
    # Get the AI roadmap
    roadmap = await get_hiring_roadmap(selected_cand)
    
    return templates.TemplateResponse(request, "finalize.html", {
        "request": request,
        "selected_cand": selected_cand,
        "roadmap": roadmap
    })