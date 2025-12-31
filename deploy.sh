#!/bin/bash
set -e

# PDF Audiobook Platform Deployment Script
# Usage: ./deploy.sh [frontend|backend|firestore|all]

PROJECT_ID="${GCP_PROJECT_ID:-your-project-id}"
REGION="${GCP_REGION:-us-central1}"
SERVICE_NAME="pdf-audiobook-api"

echo "🚀 PDF Audiobook Platform Deployment"
echo "Project: $PROJECT_ID"
echo "Region: $REGION"
echo ""

deploy_backend() {
    echo "📦 Deploying Backend to Cloud Run..."
    
    cd backend
    
    # Build and deploy to Cloud Run
    gcloud run deploy $SERVICE_NAME \
        --source . \
        --project $PROJECT_ID \
        --region $REGION \
        --platform managed \
        --allow-unauthenticated \
        --set-env-vars "FIREBASE_PROJECT_ID=$PROJECT_ID,GCP_PROJECT_ID=$PROJECT_ID" \
        --set-secrets "ELEVENLABS_API_KEY=elevenlabs-api-key:latest,GEMINI_API_KEY=gemini-api-key:latest" \
        --memory 1Gi \
        --cpu 1 \
        --timeout 300 \
        --min-instances 0 \
        --max-instances 10
    
    # Get the service URL
    BACKEND_URL=$(gcloud run services describe $SERVICE_NAME --project $PROJECT_ID --region $REGION --format 'value(status.url)')
    echo "✅ Backend deployed: $BACKEND_URL"
    
    cd ..
    echo "$BACKEND_URL"
}

deploy_frontend() {
    echo "🎨 Deploying Frontend to Firebase Hosting..."
    
    # Get backend URL for API calls
    BACKEND_URL=$(gcloud run services describe $SERVICE_NAME --project $PROJECT_ID --region $REGION --format 'value(status.url)' 2>/dev/null || echo "")
    
    cd frontend
    
    # Build frontend
    echo "Building frontend..."
    npm run build
    
    cd ../infrastructure
    
    # Deploy to Firebase Hosting
    firebase deploy --only hosting --project $PROJECT_ID
    
    echo "✅ Frontend deployed to Firebase Hosting"
    cd ..
}

deploy_firestore() {
    echo "🔥 Deploying Firestore rules and indexes..."
    
    cd infrastructure
    firebase deploy --only firestore --project $PROJECT_ID
    echo "✅ Firestore rules deployed"
    cd ..
}

setup_secrets() {
    echo "🔐 Setting up secrets in Secret Manager..."
    echo "Make sure you have created these secrets:"
    echo "  - elevenlabs-api-key"
    echo "  - gemini-api-key"
    echo ""
    echo "Create them with:"
    echo "  gcloud secrets create elevenlabs-api-key --project $PROJECT_ID"
    echo "  echo -n 'your-key' | gcloud secrets versions add elevenlabs-api-key --data-file=- --project $PROJECT_ID"
}

case "${1:-all}" in
    backend)
        deploy_backend
        ;;
    frontend)
        deploy_frontend
        ;;
    firestore)
        deploy_firestore
        ;;
    secrets)
        setup_secrets
        ;;
    all)
        deploy_firestore
        deploy_backend
        deploy_frontend
        echo ""
        echo "🎉 Full deployment complete!"
        ;;
    *)
        echo "Usage: ./deploy.sh [frontend|backend|firestore|secrets|all]"
        exit 1
        ;;
esac
