from fastapi import APIRouter, HTTPException, Depends
from app.models import ScrapeRequest, ScrapeResponse
from app.core.parser import parse_html
from app.state import get_state


router = APIRouter()


@router.get("/health")
def health_check(state=Depends(get_state)):
    """Health check endpoint for Docker/Orchestrator."""
    return {
        "status": "healthy",
        "proxies_active": len(state.rotator.healthy_proxies) if state.rotator else 0
    }


@router.post("/scrape", response_model=ScrapeResponse)
def scrape_endpoint(request: ScrapeRequest, state=Depends(get_state)):
    """Main scraping endpoint."""
    if not state.client:
        raise HTTPException(status_code=503, detail="Service not initialized")

    proxy = None
    if state.rotator:
        proxy = state.rotator.get_proxy()
        state.client.set_proxy(proxy)
    else:
        state.client.set_proxy(None)

    try:
        response, elapsed_ms = state.client.fetch(str(request.url))

        if response.status_code != 200:
            raise HTTPException(
                status_code=response.status_code,
                detail=f"Target returned status {response.status_code}"
            )

        # Parse the content
        parsed_data = parse_html(response.text, str(request.url), request.extract_all)

        return ScrapeResponse(
            success=True,
            data=parsed_data,
            proxy_used=proxy.identifier if proxy else "None",
            elapsed_ms=elapsed_ms
        )

    except HTTPException:
        raise
    except Exception as e:
        if state.rotator and proxy:
            state.rotator.remove_proxy(proxy)

        raise HTTPException(status_code=500, detail=str(e))
